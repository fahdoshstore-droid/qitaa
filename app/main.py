from __future__ import annotations

import os

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from . import bot, orders, sourcing
from .security import BodyLimit, rate_limit
from .search import search as run_search

app = FastAPI(title="QITAA Parts — Unified")
app.add_middleware(BodyLimit)
app.include_router(sourcing.router)
app.include_router(orders.router)
WEB = os.path.join(os.path.dirname(os.path.dirname(__file__)), "web")


class SearchRequest(BaseModel):
    query: str = ""
    brand: str = ""
    condition: str = ""
    origin: str = ""


@app.get("/health")
def health():
    return {"status": "ok", "service": "qitaa-unified", "sessions": bot.session_count()}


@app.post("/api/parts/search", dependencies=[Depends(rate_limit)])
def search(req: SearchRequest):
    return run_search(req.query, req.brand, req.condition, req.origin)


@app.post("/webhook", dependencies=[Depends(rate_limit)])
def webhook(payload: dict):
    sender, message = payload.get("from"), payload.get("message")
    if not sender or not message:
        raise HTTPException(status_code=400, detail="Missing from or message")
    return {"success": True, "reply": bot.handle_message(str(sender), str(message))}


@app.get("/")
def index():
    return FileResponse(os.path.join(WEB, "index.html"))


@app.get("/pitch")
def pitch():
    return FileResponse(os.path.join(WEB, "pitch.html"))


@app.get("/source")
def regional_search():
    return FileResponse(os.path.join(WEB, "source.html"))


@app.get("/orders")
def orders_page():
    return FileResponse(os.path.join(WEB, "orders.html"))
