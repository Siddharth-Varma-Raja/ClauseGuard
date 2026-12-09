"""POST /analyses/{id}/questions: answers from the saved results (fake database, fake model, no Firebase)."""
import asyncio
import types

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.api import lease_chat_router as lc
from app.api import translation_router as tr
from app.api.deps import get_current_user
from app.database import Base, get_db

LEASE = """1. The monthly rent is €1,800 per month.

2. The Tenant shall pay a deposit of €3,600 on signing.

3. The Landlord may enter the property at any time without prior notice.

4. The Tenant shall keep the property clean.
"""


@pytest.fixture
def client(monkeypatch):
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")

    async def make_tables():
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    asyncio.run(make_tables())

    async def db_override():
        async with AsyncSession(engine, expire_on_commit=False) as s:
            yield s

    app = FastAPI()
    app.include_router(tr.router, prefix="/api")
    app.include_router(lc.router, prefix="/api")
    app.dependency_overrides[get_db] = db_override
    app.dependency_overrides[get_current_user] = lambda: types.SimpleNamespace(id="user-1")
    monkeypatch.setattr(tr.magic, "from_buffer", lambda b, mime=True: "application/pdf")
    monkeypatch.setattr(
        tr,
        "run_upload_pipeline",
        lambda **kw: {"s3_uri": "s3://x/y", "s3_key": "y", "char_count": len(LEASE), "redacted_text": LEASE},
    )
    return TestClient(app)


def _upload(client) -> str:
    r = client.post("/api/analyses", files={"file": ("Sample-Lease.pdf", b"%PDF-1.4 x", "application/pdf")})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_question_is_answered_from_saved_results(client, monkeypatch):
    seen = {}

    async def fake_gemini(system, turns):
        seen["turns"] = turns
        return "Two clauses need attention: the deposit and landlord access."

    monkeypatch.setattr(lc, "_ask_gemini", fake_gemini)
    aid = _upload(client)
    r = client.post(
        f"/api/analyses/{aid}/questions",
        json={"question": "What is wrong in this lease?",
              "history": [{"role": "user", "text": "hi"}, {"role": "assistant", "text": "hello"}]},
    )
    assert r.status_code == 200, r.text
    assert r.json() == {"answer": "Two clauses need attention: the deposit and landlord access."}
    prompt = seen["turns"][-1][1]
    assert "Deposit" in prompt and "Landlord access" in prompt
    assert "TENANT QUESTION: What is wrong in this lease?" in prompt
    assert "Sample-Lease" not in prompt                  # no file name
    assert "The Landlord may enter the property" not in prompt   # whole clauses are not sent, only short evidence quotes


def test_model_failure_gives_summary_from_saved_results(client, monkeypatch):
    async def broken(system, turns):
        raise RuntimeError("model down")

    monkeypatch.setattr(lc, "_ask_gemini", broken)
    aid = _upload(client)
    r = client.post(f"/api/analyses/{aid}/questions", json={"question": "What is wrong?"})
    assert r.status_code == 200
    assert "flagged 2 clauses worth checking" in r.json()["answer"]


def test_empty_question_is_400_and_missing_is_422(client):
    aid = _upload(client)
    assert client.post(f"/api/analyses/{aid}/questions", json={"question": "  "}).status_code == 400
    assert client.post(f"/api/analyses/{aid}/questions", json={}).status_code == 422


def test_unknown_analysis_is_404(client):
    r = client.post("/api/analyses/does-not-exist/questions", json={"question": "What is wrong?"})
    assert r.status_code == 404


# ── _ask_gemini: the async Gemini client, timeouts and the backup model ─────────

def _fake_client(behaviour):
    """A genai client whose aio.models.generate_content runs behaviour(model)."""
    class AsyncModels:
        async def generate_content(self, *, model, contents, config):
            return await behaviour(model)
    return types.SimpleNamespace(aio=types.SimpleNamespace(models=AsyncModels()))


def test_ask_gemini_uses_the_async_client(monkeypatch):
    async def answer(model):
        return types.SimpleNamespace(text=f"answer from {model}")

    monkeypatch.setattr(lc, "get_genai_client", lambda: _fake_client(answer))
    assert asyncio.run(lc._ask_gemini("system", [("user", "hi")])) == f"answer from {lc.MODEL_NAMES[0]}"


def test_each_model_gets_little_thinking_and_an_output_limit(monkeypatch):
    """Thinking made broad questions take over 12 s, so it is kept low (first model) or off (backup)."""
    configs = {}

    class AsyncModels:
        async def generate_content(self, *, model, contents, config):
            configs[model] = config
            if model == lc.MODEL_NAMES[0]:
                raise RuntimeError("first model down")
            return types.SimpleNamespace(text="ok")

    monkeypatch.setattr(lc, "get_genai_client", lambda: types.SimpleNamespace(aio=types.SimpleNamespace(models=AsyncModels())))
    assert asyncio.run(lc._ask_gemini("system", [("user", "hi")])) == "ok"
    first, backup = (configs[m] for m in lc.MODEL_NAMES)
    assert first.thinking_config.thinking_level.value.lower() == "low"
    assert backup.thinking_config.thinking_budget == 0
    assert first.max_output_tokens == backup.max_output_tokens == lc.MAX_OUTPUT_TOKENS
    assert first.system_instruction == "system"


def test_slow_first_model_is_cancelled_and_backup_answers(monkeypatch):
    first, backup = lc.MODEL_NAMES[0], lc.MODEL_NAMES[1]
    cancelled = []

    async def behaviour(model):
        if model == first:
            try:
                await asyncio.sleep(5)
            except asyncio.CancelledError:
                cancelled.append(model)
                raise
        return types.SimpleNamespace(text=f"answer from {model}")

    monkeypatch.setattr(lc, "get_genai_client", lambda: _fake_client(behaviour))
    monkeypatch.setattr(lc, "TIMEOUT_SECONDS", 0.05)
    assert asyncio.run(lc._ask_gemini("system", [("user", "hi")])) == f"answer from {backup}"
    assert cancelled == [first]  # the timed-out call was stopped, not left running


def test_both_models_timing_out_raises_for_the_fallback(monkeypatch):
    async def never(model):
        await asyncio.sleep(5)

    monkeypatch.setattr(lc, "get_genai_client", lambda: _fake_client(never))
    monkeypatch.setattr(lc, "TIMEOUT_SECONDS", 0.05)
    with pytest.raises(asyncio.TimeoutError):
        asyncio.run(lc._ask_gemini("system", [("user", "hi")]))


def test_questions_are_answered_while_others_wait_for_gemini(monkeypatch):
    """Ten questions waiting on Gemini at once all finish in about one call's time:
    nothing queues behind a worker-thread pool."""
    async def answer(model):
        await asyncio.sleep(0.2)
        return types.SimpleNamespace(text="ok")

    monkeypatch.setattr(lc, "get_genai_client", lambda: _fake_client(answer))

    async def ten_at_once():
        loop = asyncio.get_running_loop()
        start = loop.time()
        answers = await asyncio.gather(*(lc._ask_gemini("s", [("user", "q")]) for _ in range(10)))
        return answers, loop.time() - start

    answers, seconds = asyncio.run(ten_at_once())
    assert answers == ["ok"] * 10
    assert seconds < 1.0
