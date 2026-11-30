"""``create_openai_chat`` works against a fake client: no network, no key needed."""

import sys
from types import ModuleType, SimpleNamespace

from aw.util import create_openai_chat


def test_create_openai_chat_uses_the_client_without_a_live_call(monkeypatch):
    calls = []

    def create(**kwargs):
        calls.append(kwargs)
        message = SimpleNamespace(content="4")
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])

    fake = ModuleType("openai")
    fake.OpenAI = lambda: SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=create))
    )
    monkeypatch.setitem(sys.modules, "openai", fake)

    chat = create_openai_chat("some-model", temperature=0)
    assert chat("What is 2+2?", max_tokens=5) == "4"
    assert calls == [
        {
            "model": "some-model",
            "messages": [{"role": "user", "content": "What is 2+2?"}],
            "temperature": 0,
            "max_tokens": 5,
        }
    ]
