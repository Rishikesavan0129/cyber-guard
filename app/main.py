import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import List, Literal, Optional

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from app.audit import Audit, ReviewError
from app.model import load_classifier
from app.pipeline import Pipeline
from app.security import check_credentials, create_token, verify

log = logging.getLogger("cyberguard")          # never log comment text, only metadata


class Comment(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    source: str = Field(default="generic", pattern="^(generic|twitter|instagram)$")


class Login(BaseModel):
    username: str = Field(max_length=100)
    password: str = Field(max_length=200)


class Review(BaseModel):
    final_action: Literal["ALLOW", "REMOVE", "ESCALATE"]
    note: str = Field(default="", max_length=500)


class Result(BaseModel):
    id: Optional[int] = None
    clean_text: str
    pii_types: List[str]
    label: str
    confidence: float
    action: str
    source: str
    ms: float
    stages: List[dict] = []


STATIC = Path(__file__).parent / "static"


def create_app(rate_limit: Optional[str] = None, audit_path: Optional[str] = None) -> FastAPI:
    rate = rate_limit or os.getenv("RATE_LIMIT", "30/minute")
    limiter = Limiter(key_func=get_remote_address)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.pipe = Pipeline(load_classifier())
        yield

    app = FastAPI(title="CyberGuard", lifespan=lifespan)
    app.state.audit = Audit(audit_path or os.getenv("AUDIT_DB", "data/audit.db"))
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
        out = request.app.state.pipe.run(body.text)
        log.info("source=%s label=%s action=%s pii=%d ms=%s", body.source, out["label"], out["action"],
                 len(out["pii_types"]), out["ms"])
        did = request.app.state.audit.log_decision(out, body.source)
        return Result(id=did, source=body.source, **out)

    @app.get("/queue")
    @limiter.limit("120/minute")
    def queue(request: Request, limit: int = 50, user=Depends(verify)):
        return request.app.state.audit.queue(max(1, min(limit, 200)))

    @app.post("/review/{decision_id}")
    @limiter.limit("120/minute")
    def review(request: Request, decision_id: int, body: Review, user=Depends(verify)):
        try:
            rid = request.app.state.audit.review(decision_id, user["sub"], body.final_action, body.note)
        except ReviewError as e:
            raise HTTPException(status_code={"not_found": 404, "not_reviewable": 400, "already_reviewed": 409}[e.code], detail=e.code)
        log.info("review id=%s final=%s", decision_id, body.final_action)
        return {"review_id": rid, "decision_id": decision_id, "final_action": body.final_action}

    @app.get("/audit")
    @limiter.limit("120/minute")
    def audit(request: Request, limit: int = 100, offset: int = 0, user=Depends(verify)):
        return request.app.state.audit.decisions(max(1, min(limit, 500)), max(0, offset))

    @app.get("/audit/verify")
    @limiter.limit("30/minute")
    def audit_verify(request: Request, user=Depends(verify)):
        return request.app.state.audit.verify()

    @app.get("/stats")
    @limiter.limit("120/minute")
    def stats(request: Request, user=Depends(verify)):
        return request.app.state.audit.stats()

    @app.middleware("http")
    async def headers(request: Request, call_next):
        resp = await call_next(request)
        resp.headers["X-Content-Type-Options"] = "nosniff"; resp.headers["Referrer-Policy"] = "no-referrer"
        if request.url.path == "/" or request.url.path.startswith("/static"):
            resp.headers["Content-Security-Policy"] = "default-src 'self'; frame-ancestors 'none'"; resp.headers["X-Frame-Options"] = "DENY"
        return resp

    @app.get("/", include_in_schema=False)
    def console():
        return FileResponse(STATIC / "index.html")

    app.mount("/static", StaticFiles(directory=STATIC), name="static")

    return app


app = create_app()
