import logging
import os
import re
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import List, Optional

from fastapi import Depends, FastAPI, HTTPException, Request
from pydantic import BaseModel, Field
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from app.model import SAFE_LABEL, load_classifier
from app.normalize import normalize_text
from app.pii import redact
from app.security import check_credentials, create_token, verify

log = logging.getLogger("cyberguard")          # never log comment text, only metadata


def _load_patterns() -> List[re.Pattern]:
    path = Path(os.getenv("ESCALATION_FILE", "config/escalation_patterns.txt"))
    if not path.exists():
        return []
    lines = [l.strip() for l in path.read_text(encoding="utf-8").splitlines()]
    return [re.compile(l, re.I) for l in lines if l and not l.startswith("#")]


class Comment(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    source: str = Field(default="generic", pattern="^(generic|twitter|instagram)$")


class Login(BaseModel):
    username: str = Field(max_length=100)
    password: str = Field(max_length=200)


class Result(BaseModel):
    clean_text: str
    pii_types: List[str]
    label: str
    confidence: float
    action: str
    source: str
    ms: float


def create_app(rate_limit: Optional[str] = None) -> FastAPI:
    rate = rate_limit or os.getenv("RATE_LIMIT", "30/minute")
    limiter = Limiter(key_func=get_remote_address)
    patterns = _load_patterns()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.clf = load_classifier()
        yield

    app = FastAPI(title="CyberGuard", lifespan=lifespan)
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.post("/token")
    @limiter.limit("10/minute")
    def token(request: Request, body: Login):
        if not check_credentials(body.username, body.password):
            raise HTTPException(status_code=401, detail="Bad credentials")
        return {"access_token": create_token(body.username), "token_type": "bearer"}

    @app.post("/moderate", response_model=Result)
    @limiter.limit(rate)
    def moderate(request: Request, body: Comment, user=Depends(verify)):
        t0 = time.perf_counter()
        clean, found = redact(body.text)              # 1. hide personal data first
        escalate = any(p.search(clean) for p in patterns)
        label, conf = request.app.state.clf.predict(normalize_text(clean))   # 2. then classify
        if escalate:
            action = "ESCALATE_TO_HUMAN"
        elif label != SAFE_LABEL:
            action = "FLAG_FOR_REVIEW"
        else:
            action = "ALLOW"
        ms = round((time.perf_counter() - t0) * 1000, 2)
        log.info("source=%s label=%s action=%s pii=%d ms=%s", body.source, label, action, len(found), ms)
        return Result(clean_text=clean, pii_types=found, label=label, confidence=round(conf, 3),
                      action=action, source=body.source, ms=ms)

    return app


app = create_app()
