"""Altira Assist API.

POST /chat            stream one agent turn as Server-Sent Events
GET  /replay/next     next scripted line for a chat (presenter drawer)
POST /reset           end a chat
GET  /trip/{code}     the trip page for a booking, before any chat changes it
GET  /scenarios       scenarios the presenter can pick
GET  /health          status of the model, logging and guardrail
GET  /presenter/state console links and the demo project's state (presenter page)
POST /presenter/reset put the demo project back to its staged state

Run: .venv/bin/uvicorn backend.app:app --port 8000
"""
from __future__ import annotations

import asyncio
import json
import time
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sse_starlette.sse import EventSourceResponse

from backend import config, controls, observability, presenter, scenarios, tools
from backend.agent import ChatSession

SESSION_TTL_SECONDS = 2 * 60 * 60
_chats: dict[str, tuple[ChatSession, float]] = {}


@asynccontextmanager
async def lifespan(_: FastAPI):
    await asyncio.to_thread(controls.init_agent_control)
    yield
    for chat, _ in _chats.values():
        chat.close()
    await controls.shutdown()


app = FastAPI(title="Altira Assist", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in (config.env("CORS_ORIGINS", "http://localhost:3000") or "").split(",")],
    allow_methods=["*"],
    allow_headers=["*"],
)


class ChatRequest(BaseModel):
    message: str
    chat_id: str | None = None
    scenario_id: str | None = None
    metadata: dict[str, Any] | None = None
    timeout_rate: float | None = None
    started_at: datetime | None = None  # first message only; backdates the logged session


class ResetRequest(BaseModel):
    chat_id: str


def _evict() -> None:
    now = time.time()
    for chat_id, (chat, seen) in list(_chats.items()):
        if now - seen > SESSION_TTL_SECONDS:
            chat.close()
            _chats.pop(chat_id, None)


def _get_or_create(req: ChatRequest) -> ChatSession:
    _evict()
    if req.chat_id and req.chat_id in _chats:
        chat = _chats[req.chat_id][0]
    else:
        metadata = req.metadata or scenarios.live_metadata(req.scenario_id)
        if req.started_at and (req.started_at.tzinfo is None or req.started_at > datetime.now(req.started_at.tzinfo)):
            raise HTTPException(400, "started_at needs a timezone and must be in the past")
        chat = ChatSession(metadata=metadata, started_at=req.started_at)
        if req.timeout_rate is not None:
            chat.world.timeout_rate = req.timeout_rate
        elif req.metadata is None:
            # Browser chats (the presenter) never send metadata; a random search timeout would break a take.
            chat.world.timeout_rate = 0.0
        if req.chat_id:
            chat.id = req.chat_id
    _chats[chat.id] = (chat, time.time())
    return chat


@app.post("/chat")
async def chat_endpoint(req: ChatRequest):
    text = req.message.strip()
    if not text:
        raise HTTPException(400, "message is empty")
    chat = _get_or_create(req)

    async def stream():
        yield {"data": json.dumps({"type": "session", "chat_id": chat.id})}
        async for event in chat.run_turn(text):
            yield {"data": json.dumps(event)}
        _chats[chat.id] = (chat, time.time())

    return EventSourceResponse(stream(), ping=15)


@app.get("/replay/next")
async def replay_next(scenario_id: str = "hero_jordan", chat_id: str | None = None, include_closing: bool = True):
    lines = scenarios.scripted_lines(scenario_id)
    if not lines:
        raise HTTPException(404, f"no scripted lines for {scenario_id}")
    h = scenarios.hero()
    if scenario_id == h["id"] and include_closing and h.get("closing"):
        lines.append(h["closing"])
    turns = _chats[chat_id][0].turns if chat_id and chat_id in _chats else 0
    if turns >= len(lines):
        return {"line": None, "index": turns, "total": len(lines), "done": True}
    return {"line": lines[turns], "index": turns, "total": len(lines), "done": False}


@app.post("/reset")
async def reset(req: ResetRequest):
    entry = _chats.pop(req.chat_id, None)
    if not entry:
        return {"ok": True, "session_id": None, "trace_url": None}
    chat = entry[0]
    session_id = await asyncio.to_thread(chat.close)
    return {"ok": True, "session_id": session_id, "outcome": chat.outcome,
            "trace_url": observability.session_url(session_id)}


@app.get("/trip/{code}")
async def trip(code: str):
    b = next((b for b in tools.all_bookings() if b["confirmation_code"] == code.strip().upper()), None)
    if b is None:
        raise HTTPException(404, f"no booking {code}")
    return tools.trip_view(b)


@app.get("/scenarios")
async def list_scenarios():
    h = scenarios.hero()
    items = [{"id": h["id"], "label": f"Hero: Jordan ({h['booking']})", "booking": h["booking"], "lines": len(h["lines"])}]
    for fb in scenarios.load()["feedback_scenarios"]:
        items.append({"id": fb["id"], "label": f"{fb['id']} ({fb['booking']})", "booking": fb["booking"],
                      "lines": len(fb["lines"])})
    items.append({"id": "live", "label": "Free chat", "booking": h["booking"], "lines": 0})
    return {"scenarios": items}


@app.get("/health")
async def health():
    project_id, log_stream_id = await asyncio.to_thread(observability.resolve_ids)
    return {
        "ok": True,
        "model": config.model_name(),
        "observability": {
            "enabled": config.observability_enabled(),
            "project": config.project_name(),
            "log_stream": config.log_stream_name(),
            "project_id": project_id,
            "log_stream_id": log_stream_id,
        },
        "guardrail": controls.status(),
        "active_chats": len(_chats),
    }


@app.get("/presenter/state")
async def presenter_state(refresh: bool = False):
    try:
        return await asyncio.to_thread(presenter.state, refresh)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, str(e)[:300]) from e


@app.post("/presenter/reset")
async def presenter_reset():
    closed = 0
    for chat_id in list(_chats):
        chat, _ = _chats.pop(chat_id)
        await asyncio.to_thread(chat.close)
        closed += 1
    steps = await asyncio.to_thread(presenter.reset)
    steps.append({"step": "Open chats", "ok": True, "detail": f"ended {closed}"})
    return {"ok": all(s["ok"] for s in steps), "steps": steps}
