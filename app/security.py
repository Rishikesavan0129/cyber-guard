import hmac
import os
import time

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPBearer

bearer = HTTPBearer(auto_error=False)


def _secret() -> str:
    return os.environ["JWT_SECRET"]          # required; never hard-code


def create_token(sub: str, ttl: int = 3600) -> str:
    return jwt.encode({"sub": sub, "exp": int(time.time()) + ttl}, _secret(), algorithm="HS256")


def verify(cred=Depends(bearer)):
    if cred is None:
        raise HTTPException(status_code=401, detail="Missing token")
    try:
        return jwt.decode(cred.credentials, _secret(), algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="Invalid or expired token")


def check_credentials(user: str, password: str) -> bool:
    ok_user = hmac.compare_digest(user.encode(), os.environ["API_USER"].encode())
    ok_pass = hmac.compare_digest(password.encode(), os.environ["API_PASSWORD"].encode())
    return ok_user and ok_pass
