"""微信订阅消息服务（0.25.0）：模板缺失/无额度记 skipped，额度账实相符，绝不阻塞订单主事务。

- access_token 进程内缓存并提前 300s 刷新；日志只记 errcode 与异常类名，绝不写 secret/token/完整 URL
- 每个订单每个事件（dedup_key 区分改期目标）只发一次：notification_logs 唯一约束兜底并发
- 用户每次 tap 授权额度 +1，发送成功 -1；微信返回 43101（未订阅/拒收）写 failed 并清零额度
"""
import logging
import time
from urllib.parse import quote

import httpx
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.models.entities import NotificationLog, Order, PushSubscription, User

logger = logging.getLogger(__name__)

_TOKEN_URL = "https://api.weixin.qq.com/cgi-bin/token"
_SEND_URL = "https://api.weixin.qq.com/cgi-bin/message/subscribe/send"
_TOKEN_MARGIN_SECONDS = 300

_token_cache: dict = {"token": "", "expires_at": 0.0}

# cancel 暂不映射业务进度模板，避免拿接单/改期模板发取消语义造成误导
_KIND_TEMPLATE_FIELD: dict[str, str | None] = {
    "accept": "wechat_tpl_accept",
    "reslot": "wechat_tpl_reslot",
    "done": "wechat_tpl_done",
    "cancel": None,
}
_KIND_LABEL = {"accept": "订单已接单", "reslot": "预约时间已调整", "done": "结算已完成", "cancel": "订单已取消"}


def _transport(url: str, payload: dict | None = None, method: str = "GET") -> dict:
    """独立网络传输函数，便于测试 monkeypatch；生产走 httpx（main.py 已将 httpx 日志提级到 WARNING）。"""
    if method.upper() == "POST":
        resp = httpx.post(url, json=payload or {}, timeout=8.0)
    else:
        resp = httpx.get(url, timeout=8.0)
    resp.raise_for_status()
    return resp.json()


def get_access_token(settings: Settings) -> str:
    now = time.time()
    if _token_cache["token"] and _token_cache["expires_at"] - now > _TOKEN_MARGIN_SECONDS:
        return _token_cache["token"]
    url = (
        f"{_TOKEN_URL}?grant_type=client_credential"
        f"&appid={quote(settings.wechat_appid)}&secret={quote(settings.wechat_secret)}"
    )
    data = _transport(url)
    token = data.get("access_token")
    if not token:
        raise RuntimeError(f"access_token 获取失败 errcode={data.get('errcode')}")
    _token_cache["token"] = token
    _token_cache["expires_at"] = now + float(data.get("expires_in", 7200))
    return token


def _has_log(db: Session, order_id: int, template_type: str, dedup_key: str) -> bool:
    return db.scalar(
        select(NotificationLog.id).where(
            NotificationLog.order_id == order_id,
            NotificationLog.template_type == template_type,
            NotificationLog.dedup_key == dedup_key,
        )
    ) is not None


def _write_log(db: Session, order_id: int | None, user_id: int | None, template_type: str,
               dedup_key: str, status: str, detail: str) -> None:
    db.add(NotificationLog(
        order_id=order_id, user_id=user_id, template_type=template_type,
        dedup_key=dedup_key, status=status, detail=detail[:200],
    ))
    db.commit()


def _build_message_data(order: Order, kind: str) -> dict:
    title = _KIND_LABEL.get(kind, "订单进度提醒")
    detail = f"{order.time_slot or ''}" if kind in ("accept", "reslot") else "请到「我的-订单」查看明细"
    return {
        "thing1": {"value": title[:20]},
        "character_string2": {"value": (order.order_no or str(order.id))[:32]},
        "thing3": {"value": (detail or "仓笑回收站")[:20]},
    }


def send_order_event(db: Session, order_id: int, kind: str, dedup_key: str = "",
                     settings: Settings | None = None) -> None:
    """发送订单事件通知；吞掉所有异常，调用方（订单主事务已 commit）绝不受影响。"""
    try:
        settings = settings or get_settings()
        if _has_log(db, order_id, kind, dedup_key):
            return
        field = _KIND_TEMPLATE_FIELD.get(kind)
        tpl_id = (getattr(settings, field) or "").strip() if field else ""
        order = db.get(Order, order_id)
        if order is None or order.user_id is None:
            _write_log(db, order_id, order.user_id if order else None, kind, dedup_key, "skipped", "无关联小程序用户")
            return
        if not tpl_id:
            detail = "模板未配置" if kind != "cancel" else "模板未配置（取消事件未启用对应模板）"
            _write_log(db, order_id, order.user_id, kind, dedup_key, "skipped", detail)
            return
        user = db.get(User, order.user_id)
        if user is None or not user.openid:
            _write_log(db, order_id, order.user_id, kind, dedup_key, "skipped", "用户不存在")
            return
        sub = db.scalar(
            select(PushSubscription).where(
                PushSubscription.user_id == order.user_id,
                PushSubscription.template_id == tpl_id,
            )
        )
        if sub is None or sub.quota <= 0:
            _write_log(db, order_id, order.user_id, kind, dedup_key, "skipped", "无可用订阅额度")
            return

        token = get_access_token(settings)
        data = _transport(
            f"{_SEND_URL}?access_token={quote(token)}",
            payload={
                "touser": user.openid,
                "template_id": tpl_id,
                "page": f"pages/order-detail/order-detail?id={order.id}",
                "data": _build_message_data(order, kind),
            },
            method="POST",
        )
        errcode = int(data.get("errcode", -1))
        if errcode == 0:
            db.execute(
                update(PushSubscription)
                .where(PushSubscription.id == sub.id, PushSubscription.quota > 0)
                .values(quota=PushSubscription.quota - 1)
            )
            _write_log(db, order_id, order.user_id, kind, dedup_key, "sent", "ok")
            return
        if errcode in (40001, 40014, 42001):
            # token 失效：清缓存便于下次重取
            _token_cache["token"] = ""
            _token_cache["expires_at"] = 0.0
        if errcode == 43101:
            # 用户取消订阅/拒收：额度清零，不再无效外呼
            db.execute(update(PushSubscription).where(PushSubscription.id == sub.id).values(quota=0))
        _write_log(db, order_id, order.user_id, kind, dedup_key, "failed", f"errcode={errcode}")
    except IntegrityError:
        db.rollback()  # 并发撞 uq_notification_logs_dedup：对方已记账，安静返回
    except Exception as exc:
        db.rollback()
        # 只记异常类名，绝不打印可能带 secret/token 的异常 URL
        logger.warning("订阅通知发送异常 order_id=%s kind=%s err=%s", order_id, kind, type(exc).__name__)
