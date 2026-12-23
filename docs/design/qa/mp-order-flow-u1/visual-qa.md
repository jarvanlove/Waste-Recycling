# Visual QA Report: mp-order-flow-u1（0.25.0 增量：赊账完成单与微信进度提醒）

## Verdict
- Release: **Pass**
- 隔离临时库 + 真实 uvicorn（配置非空 `WECHAT_TPL_ACCEPT/RESLOT/DONE` 测试值）+ 375×812 真实小程序页面托架实拍。

## Golden 对照与增量设计
- 保留刀 3 已验收的已完成详情与电子结算单卡（`m8-order-detail-done.png`）。
- 赊账完成单（`m7b-credit-detail-notify-375.png`）：
  - 墨绿 Hero 主标题 `已完成` + 右上角「赊账挂账」胶囊，金额标签「赊账应付」（不误导为已实收），大字 `¥9.60`。
  - Hero 下方「微信进度提醒」卡片：标题 + 两行说明 + 实心松绿「开启提醒」主按钮（`#2F5D3A` 底白字，7.64:1）。
  - 明细底部结算方式：「赊账挂账　暂未付款，请与站长线下结清」（区别于普通单的「线下已结清」）。
- 点击开启提醒后（`m7c-credit-detail-notify-on-375.png`）：出现「已开启微信提醒」Toast 反馈，页面布局无跳动、无溢出。

## 实测订阅链路证据
- `wx.requestSubscribeMessage` 被真实调用 1 次，`tmplIds` = `['QA_TPL_ACCEPT', 'QA_TPL_RESLOT', 'QA_TPL_DONE']`。
- 授权 `accept` 结果真实上报后端 `POST /api/notify/subscribe`：body `{"results": {"QA_TPL_ACCEPT": "accept", "QA_TPL_RESLOT": "accept", "QA_TPL_DONE": "accept"}}`。
- Toast 实测记录：`['已开启微信提醒']`。
- 未配置模板降级：拦截 `/api/site` 使模板 ID 全空后，`canNotify=False`、`.notify-card` 数量 `0`（完全不渲染、不弹窗）。

## 指标
- 两张实拍 `docScrollWidth = 375`，最小字号 12px、`<12px` 数 0、最小触控高 44px、pageerror 0。

## P0 / P1 / P2
- P0: None / P1: None / P2: None

## Evidence Reviewed
- `docs/design/qa/mp-order-flow-u1/m7-order-detail-accepted.png`
- `docs/design/qa/mp-order-flow-u1/m8-order-detail-done.png`
- `docs/design/qa/mp-order-flow-u1/m7b-credit-detail-notify-375.png`
- `docs/design/qa/mp-order-flow-u1/m7c-credit-detail-notify-on-375.png`

## Required Follow-up
- 无
