import logging
import os
from contextlib import asynccontextmanager
from typing import List, Optional

from fastapi import Depends, FastAPI, HTTPException, Request
from pydantic import BaseModel, Field
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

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


class Result(BaseModel):
    clean_text: str
    pii_types: List[str]
    label: str
    confidence: float
    action: str
    source: str
    ms: float
    stages: List[dict] = []


def create_app(rate_limit: Optional[str] = None) -> FastAPI:
    rate = rate_limit or os.getenv("RATE_LIMIT", "30/minute")
    limiter = Limiter(key_func=get_remote_address)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.pipe = Pipeline(load_classifier())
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
        out = request.app.state.pipe.run(body.text)
        log.info("source=%s label=%s action=%s pii=%d ms=%s", body.source, out["label"], out["action"],
                 len(out["pii_types"]), out["ms"])
        return Result(source=body.source, **out)

    return app


app = create_app()
