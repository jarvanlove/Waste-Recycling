from app.agent.client import ChatClient
from app.agent.tools import TOOL_SPECS


def test_tool_specs_shape():
    assert len(TOOL_SPECS) == 2
    names = set()
    for spec in TOOL_SPECS:
        assert spec["type"] == "function"
        names.add(spec["function"]["name"])
        assert spec["function"]["parameters"]["type"] == "object"
    assert names == {"get_today_prices", "get_order"}


def test_client_init():
    client = ChatClient(base_url="https://x", api_key="k", model="m")
    assert client.base_url == "https://x"
    assert client.api_key == "k"
    assert client.model == "m"


def test_agent_chat_501(client):
    resp = client.post("/api/agent/chat", json={"message": "hi"})
    assert resp.status_code == 501
