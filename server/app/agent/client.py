"""OpenAI 兼容聊天客户端封装：单轮直答 + tool 本地执行循环。

- client 可注入（测试用 Fake），未注入时惰性建 openai.OpenAI（timeout 15s）
- 网络错/5xx/超时透传 openai 异常，不在本层吞 —— 由 engine 统一兜底规则引擎
"""
import json


class ChatClient:
    def __init__(self, base_url: str, api_key: str, model: str, client=None):
        self.base_url = base_url
        self.api_key = api_key
        self.model = model
        self._client = client

    def _ensure(self):
        if self._client is None:
            from openai import OpenAI

            # 对抗审查 F13：max_retries=1 限重试，主备串行最坏预算 ≈ 12s×2×2 < 小程序 60s 上限
            self._client = OpenAI(base_url=self.base_url, api_key=self.api_key, timeout=12, max_retries=1)
        return self._client

    def chat(self, messages: list[dict], tools: list[dict] | None = None,
             execute=None, max_rounds: int = 4) -> str:
        """跑 tool 循环，返回最终文本。无文本且无 tool_calls → ValueError（上层兜底）。"""
        msgs = [dict(m) for m in messages]
        last_text = ""
        for _ in range(max_rounds):
            resp = self._ensure().chat.completions.create(
                model=self.model,
                messages=msgs,
                tools=tools,
                tool_choice="auto" if tools else None,
                max_tokens=800,  # 0.17.0：带思考链模型 + get_order 多行 JSON 时 400 会截断正文
                temperature=0.3,
            )
            choice = resp.choices[0]
            if getattr(choice, "finish_reason", None) == "length":
                raise ValueError("LLM 输出被 max_tokens 截断")
            msg = choice.message
            text = (msg.content or "").strip()
            calls = msg.tool_calls or []
            if not calls:
                if text:
                    return text
                raise ValueError("LLM 返回空响应")
            if execute is None:
                raise ValueError("LLM 请求工具但未提供 execute")
            # 对抗审查 F3：tool 续轮必须回传 reasoning_content（MiniMax-M4 要求；DeepSeek 思考模式缺省 400）
            assistant_msg = {
                "role": "assistant",
                "content": msg.content,
                "tool_calls": [
                    {
                        "id": c.id,
                        "type": "function",
                        "function": {"name": c.function.name, "arguments": c.function.arguments},
                    }
                    for c in calls
                ],
            }
            reasoning = getattr(msg, "reasoning_content", None)
            if reasoning:
                assistant_msg["reasoning_content"] = reasoning
            msgs.append(assistant_msg)
            for c in calls:
                args = json.loads(c.function.arguments or "{}")
                output = execute(c.function.name, args)
                msgs.append({"role": "tool", "tool_call_id": c.id, "content": str(output)})
            last_text = text
        if not last_text:
            raise ValueError("LLM 工具轮次超限且未给出文本")
        return last_text
