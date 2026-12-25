import asyncio
import json

import httpx
import pytest

from simulation.llm import online
from simulation.llm.failures import describe_failure, is_permanent
from simulation.llm.online import GeminiProvider, OpenAIStyleProvider
from simulation.llm.pacing import WINDOW_SECONDS, RequestPacer, shared_pacer

KEY = "AQ.secret-test-key"
GEMINI_REPLY = {
    "candidates": [{"content": {"parts": [
        {"text": "let me think", "thought": True}, {"text": '{"ok": '}, {"text": "1}"},
    ]}, "finishReason": "STOP"}],
    "usageMetadata": {"promptTokenCount": 100, "cachedContentTokenCount": 40,
                      "candidatesTokenCount": 20, "thoughtsTokenCount": 5},
}
OPENAI_REPLY = {
    "choices": [{"message": {"content": '{"ok": 1}'}}],
    "usage": {"prompt_tokens": 100, "completion_tokens": 25,
              "prompt_tokens_details": {"cached_tokens": 40}},
}


def make(kind, answers, seen=None, **options):
    left = list(answers)

    def handler(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(request)
        return left.pop(0) if len(left) > 1 else left[0]

    transport = httpx.MockTransport(handler)
    if kind == "gemini":
        return GeminiProvider(api_key=KEY, model="flash-lite", transport=transport, **options)
    return OpenAIStyleProvider(
        api_key=KEY, model="vendor/model", base_url="https://ai.example.test/v1/",
        transport=transport, **options,
    )


def ask(provider, **options):
    return provider.generate_json(system_prompt="rules", user_prompt="people", max_tokens=500, **options)


def google_quota(quota_id: str) -> httpx.Response:
    return httpx.Response(429, json={"error": {"code": 429, "details": [
        {"violations": [{"quotaId": quota_id}]}, {"retryDelay": "7s"},
    ]}})


@pytest.fixture
def waits(monkeypatch):
    slept = []

    async def sleep(seconds):
        slept.append(seconds)

    monkeypatch.setattr(online.asyncio, "sleep", sleep)
    return slept


@pytest.mark.asyncio
async def test_gemini_requests_follow_googles_format() -> None:
    seen = []
    await ask(make("gemini", [httpx.Response(200, json=GEMINI_REPLY)], seen), temperature=0.7)
    body = json.loads(seen[0].content)
    assert seen[0].url.path == "/v1beta/models/flash-lite:generateContent"
    assert seen[0].headers["x-goog-api-key"] == KEY and KEY not in str(seen[0].url)
    assert body == {
        "systemInstruction": {"parts": [{"text": "rules"}]},
        "contents": [{"role": "user", "parts": [{"text": "people"}]}],
        "generationConfig": {
            "responseMimeType": "application/json", "maxOutputTokens": 500 + online.THINKING_ROOM,
        },
    }


@pytest.mark.asyncio
async def test_other_requests_follow_the_openai_format() -> None:
    seen = []
    await ask(make("custom", [httpx.Response(200, json=OPENAI_REPLY)], seen), temperature=0.7)
    assert str(seen[0].url) == "https://ai.example.test/v1/chat/completions"
    assert seen[0].headers["Authorization"] == f"Bearer {KEY}"
    assert json.loads(seen[0].content) == {
        "model": "vendor/model",
        "messages": [{"role": "system", "content": "rules"}, {"role": "user", "content": "people"}],
        "response_format": {"type": "json_object"},
    }


@pytest.mark.asyncio
@pytest.mark.parametrize("kind, body", [("gemini", GEMINI_REPLY), ("custom", OPENAI_REPLY)])
async def test_replies_are_read(kind, body) -> None:
    provider = make(kind, [httpx.Response(200, json=body)])
    reply = await ask(provider)
    usage = reply.usage
    assert reply.data == {"ok": 1}
    assert (usage.prompt_tokens, usage.prompt_cache_hit_tokens, usage.prompt_cache_miss_tokens) == (100, 40, 60)
    assert (usage.completion_tokens, usage.total_tokens) == (25, 125)
    await provider.aclose()


@pytest.mark.asyncio
async def test_a_busy_service_is_waited_for(waits) -> None:
    seen = []
    minute = google_quota("GenerateRequestsPerMinutePerProjectPerModel-FreeTier")
    assert (await ask(make("gemini", [minute, httpx.Response(503), httpx.Response(200, json=GEMINI_REPLY)], seen))).data
    asked = httpx.Response(429, headers={"retry-after": "3"}, json={})
    assert (await ask(make("custom", [asked, httpx.Response(200, json=OPENAI_REPLY)], seen))).data
    assert waits == [8.0, 6.0, 4.0] and len(seen) == 5

    seen.clear()
    with pytest.raises(httpx.HTTPStatusError) as caught:
        await ask(make("gemini", [minute], seen))
    assert len(seen) == 3 and not is_permanent(caught.value)
    assert "Try again in a minute" in describe_failure(caught.value, "gemini")


@pytest.mark.asyncio
@pytest.mark.parametrize("kind, answer", [
    ("gemini", google_quota("GenerateRequestsPerDayPerProjectPerModel-FreeTier")),
    ("custom", httpx.Response(429, json={"error": {"message": "Rate limit exceeded: free-models-per-day"}})),
    ("custom", httpx.Response(429, json={"error": {"message": "limit reached on tokens per day (TPD)"}})),
])
async def test_a_used_up_day_stops_the_run_at_once(waits, kind, answer) -> None:
    seen = []
    provider = make(kind, [answer], seen)
    for _ in range(3):
        with pytest.raises(httpx.HTTPStatusError) as caught:
            await ask(provider)
    assert len(seen) == 1 and waits == []
    assert is_permanent(caught.value) and "used up" in describe_failure(caught.value, kind)


@pytest.mark.asyncio
@pytest.mark.parametrize("kind, status, body, words", [
    ("gemini", 400, {"error": {"details": [{"reason": "API_KEY_INVALID"}]}}, "GEMINI_API_KEY"),
    ("gemini", 401, {}, "GEMINI_API_KEY"),
    ("gemini", 403, {}, "AI Studio"),
    ("gemini", 404, {}, "GEMINI_MODEL"),
    ("custom", 401, {}, "CUSTOM_API_KEY"),
    ("custom", 402, {}, "out of credit"),
    ("custom", 404, {}, "CUSTOM_API_MODEL"),
])
async def test_settings_mistakes_are_explained_and_not_repeated(waits, kind, status, body, words) -> None:
    seen = []
    with pytest.raises(httpx.HTTPStatusError) as caught:
        await ask(make(kind, [httpx.Response(status, json=body)], seen))
    assert len(seen) == 1 and is_permanent(caught.value)
    assert words in describe_failure(caught.value, kind)


@pytest.mark.asyncio
@pytest.mark.parametrize("kind, body", [
    ("gemini", {}), ("gemini", []), ("gemini", {"promptFeedback": {"blockReason": "SAFETY"}}),
    ("gemini", {"candidates": [{"content": {"parts": [{"text": '{"r": ['}]}}]}),
    ("custom", {}), ("custom", {"choices": [{"message": {"content": None}}]}),
    ("custom", {"choices": [{"message": {"content": "[1]"}}]}),
])
async def test_unusable_replies_are_errors(kind, body) -> None:
    with pytest.raises(ValueError, match="invalid structured response"):
        await ask(make(kind, [httpx.Response(200, json=body)]))


@pytest.mark.asyncio
@pytest.mark.parametrize("kind, body", [("gemini", GEMINI_REPLY), ("custom", OPENAI_REPLY)])
async def test_the_key_never_reaches_the_logs(kind, body) -> None:
    events = []

    class Audit:
        def emit(self, *args, **kwargs):
            events.append(repr((args, kwargs)))

    await ask(make(kind, [httpx.Response(200, json={**body, "note": f"you sent {KEY}"})]), audit=Audit())
    with pytest.raises(httpx.HTTPStatusError):
        await ask(make(kind, [httpx.Response(401, json={"error": f"bad key {KEY}"})]), audit=Audit())
    assert len(events) == 4 and all(KEY not in event for event in events)


def test_the_pacer_lets_a_burst_through_and_spaces_out_the_rest() -> None:
    now = [100.0]
    pacer = RequestPacer(3, clock=lambda: now[0])
    assert [pacer.reserve() for _ in range(3)] == [0, 0, 0]
    assert pacer.reserve() == WINDOW_SECONDS
    now[0] += 20
    assert pacer.reserve() == WINDOW_SECONDS - 20
    now[0] += 10 * WINDOW_SECONDS
    assert pacer.reserve() == 0
    assert shared_pacer("a", 15) is shared_pacer("a", 15) is not shared_pacer("b", 15)


@pytest.mark.asyncio
async def test_a_waiting_request_can_be_stopped() -> None:
    pacer = RequestPacer(1)
    pacer.reserve()
    waiting = asyncio.create_task(ask(make("gemini", [httpx.Response(200, json=GEMINI_REPLY)], pacer=pacer)))
    await asyncio.sleep(0.02)
    waiting.cancel()
    with pytest.raises(asyncio.CancelledError):
        await asyncio.wait_for(waiting, 1)
