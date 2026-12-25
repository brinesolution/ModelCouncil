import json

import httpx
import pytest

from simulation.llm.base import close_provider
from simulation.llm.deepseek import DeepSeekProvider
from simulation.llm.ollama import OllamaProvider


@pytest.mark.asyncio
async def test_ollama_turns_thinking_off_and_reuses_one_client() -> None:
    bodies = []

    def handler(request: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(request.content))
        return httpx.Response(200, json={"message": {"content": "{}"}, "done": True})

    provider = OllamaProvider(
        base_url="http://127.0.0.1:11434", model="qwen3:4b", transport=httpx.MockTransport(handler)
    )
    await provider.generate_json(system_prompt="s", user_prompt="u", temperature=0.1)
    client = provider._http.client()
    await provider.generate_json(system_prompt="s", user_prompt="u")
    assert provider._http.client() is client
    # Thinking used up the whole output limit and left no reply.
    assert [body["think"] for body in bodies] == [False, False]
    assert bodies[0]["options"]["temperature"] == pytest.approx(0.1)

    await close_provider(provider)
    assert client.is_closed


@pytest.mark.asyncio
async def test_deepseek_client_works_again_after_closing() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"choices": [{"message": {"content": '{"ok": 1}'}}]})

    provider = DeepSeekProvider(
        api_key="test", base_url="https://example.test", model="m", transport=httpx.MockTransport(handler)
    )
    assert (await provider.generate_json(system_prompt="s", user_prompt="u")).data == {"ok": 1}
    await close_provider(provider)
    assert (await provider.generate_json(system_prompt="s", user_prompt="u")).data == {"ok": 1}
    await close_provider(provider)


@pytest.mark.asyncio
async def test_closing_accepts_providers_without_a_client() -> None:
    await close_provider(None)
    await close_provider(object())
