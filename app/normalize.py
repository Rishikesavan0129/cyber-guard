"""Text normalisation shared by training (notebook) and serving. Keep both identical."""
import re

_URL = re.compile(r"https?://\S+|www\.\S+")
_MENTION = re.compile(r"@\w+")
_REPEAT = re.compile(r"(.)\1{3,}")
_RT = re.compile(r"^RT\s+@\w+:\s*")


def normalize_text(text: str) -> str:
    t = _RT.sub("", text)
    t = _URL.sub("http", t)
    t = _MENTION.sub("@user", t)
    t = _REPEAT.sub(r"\1\1\1", t)
    return re.sub(r"\s+", " ", t).strip()
