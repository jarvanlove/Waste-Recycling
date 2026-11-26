class ChatClient:
    """OpenAI 兼容聊天客户端封装（V1.2 接入真实调用）。"""

    def __init__(self, base_url: str, api_key: str, model: str):
        self.base_url = base_url
        self.api_key = api_key
        self.model = model

    def chat(self, messages: list[dict]) -> str:
        raise NotImplementedError("wired in V1.2")
