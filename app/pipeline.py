"""Moderation pipeline: one function per stage, each timed. The original text is never stored in the trace."""
import os
import re
import time
from pathlib import Path
from typing import Callable, List

from app.model import SAFE_LABEL
from app.normalize import normalize_text
from app.pii import redact


def load_patterns(path=None) -> List[re.Pattern]:
    p = Path(path or os.getenv("ESCALATION_FILE", "config/escalation_patterns.txt"))
    if not p.exists():
        return []
    lines = [l.strip() for l in p.read_text(encoding="utf-8").splitlines()]
    return [re.compile(l, re.I) for l in lines if l and not l.startswith("#")]


def decide(escalate: bool, label: str) -> str:
    if escalate:
        return "ESCALATE_TO_HUMAN"
    return "ALLOW" if label == SAFE_LABEL else "FLAG_FOR_REVIEW"


class Pipeline:
    def __init__(self, classifier, patterns=None, redactor: Callable = redact):
        self.clf = classifier
        self.patterns = load_patterns() if patterns is None else patterns
        self.redactor = redactor

    def run(self, text: str) -> dict:
        stages, t_all = [], time.perf_counter()

        def stage(name, fn):
            t = time.perf_counter()
            out = fn()
            stages.append({"stage": name, "ms": round((time.perf_counter() - t) * 1000, 3)})
            return out, stages[-1]

        (clean, found), s = stage("redact", lambda: self.redactor(text))
        s["detail"] = {"pii_types": found}
        hits, s = stage("escalate", lambda: [p.pattern for p in self.patterns if p.search(clean)])
        s["detail"] = {"matched": bool(hits)}
        norm, s = stage("normalize", lambda: normalize_text(clean))
        (label, conf), s = stage("classify", lambda: self.clf.predict(norm))
        s["detail"] = {"label": label, "confidence": round(conf, 3)}
        action, s = stage("decide", lambda: decide(bool(hits), label))
        s["detail"] = {"action": action}
        return {"clean_text": clean, "pii_types": found, "label": label, "confidence": round(conf, 3),
                "action": action, "stages": stages, "ms": round((time.perf_counter() - t_all) * 1000, 2)}
