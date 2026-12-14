"""Append-only, hash-chained audit log (SQLite). Stores only the REDACTED text, never the original.
Each row's hash covers the previous row's hash, so editing or deleting a middle row is detected by verify()."""
import hashlib, json, sqlite3, time
from pathlib import Path

FIELDS = ["ts", "kind", "decision_id", "actor", "source", "label", "confidence", "action", "pii_types", "clean_text", "final_action", "note", "ms"]
GENESIS = "0" * 64
SCHEMA = f"""CREATE TABLE IF NOT EXISTS events(
 id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, kind TEXT NOT NULL, decision_id INTEGER, actor TEXT, source TEXT,
 label TEXT, confidence REAL, action TEXT, pii_types TEXT, clean_text TEXT, final_action TEXT, note TEXT, ms REAL,
 prev_hash TEXT NOT NULL, hash TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS ix_decision ON events(decision_id);"""


def _hash(prev: str, vals: dict) -> str:
    body = json.dumps({f: vals.get(f) for f in FIELDS}, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256((prev + body).encode("utf-8")).hexdigest()


class ReviewError(Exception):
    def __init__(self, code: str): self.code = code


class Audit:
    def __init__(self, path):
        self.path = str(path)
        if self.path != ":memory:": Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        c = self._conn(); c.executescript(SCHEMA); c.close()

    def _conn(self):
        c = sqlite3.connect(self.path, timeout=10, isolation_level=None); c.row_factory = sqlite3.Row
        c.execute("PRAGMA journal_mode=WAL"); return c

    def _append(self, row: dict, check=None) -> int:
        c = self._conn()
        try:
            c.execute("BEGIN IMMEDIATE")
            if check: check(c)
            last = c.execute("SELECT hash FROM events ORDER BY id DESC LIMIT 1").fetchone()
            prev = last["hash"] if last else GENESIS
            vals = {f: row.get(f) for f in FIELDS}; vals["ts"] = round(time.time(), 3)
            cur = c.execute(f"INSERT INTO events({','.join(FIELDS)},prev_hash,hash) VALUES({','.join('?' * len(FIELDS))},?,?)",
                            [vals[f] for f in FIELDS] + [prev, _hash(prev, vals)])
            c.execute("COMMIT"); return cur.lastrowid
        except BaseException:
            try: c.execute("ROLLBACK")
            except sqlite3.Error: pass
            raise
        finally: c.close()

    def log_decision(self, out: dict, source: str) -> int:
        return self._append({"kind": "moderated", "source": source, "label": out["label"], "confidence": out["confidence"], "action": out["action"],
                             "pii_types": json.dumps(out["pii_types"]), "clean_text": out["clean_text"], "ms": out["ms"]})

    def review(self, decision_id: int, actor: str, final_action: str, note: str = "") -> int:
        def check(c):
            m = c.execute("SELECT action FROM events WHERE id=? AND kind='moderated'", (decision_id,)).fetchone()
            if m is None: raise ReviewError("not_found")
            if m["action"] == "ALLOW": raise ReviewError("not_reviewable")
            if c.execute("SELECT 1 FROM events WHERE kind='reviewed' AND decision_id=?", (decision_id,)).fetchone(): raise ReviewError("already_reviewed")
        return self._append({"kind": "reviewed", "decision_id": decision_id, "actor": actor, "final_action": final_action, "note": note}, check)

    def _rows(self, sql, args=()):
        c = self._conn()
        try: return [dict(r) for r in c.execute(sql, args).fetchall()]
        finally: c.close()

    def queue(self, limit=50):
        return self._rows("""SELECT m.id, m.ts, m.source, m.label, m.confidence, m.action, m.pii_types, m.clean_text FROM events m
            WHERE m.kind='moderated' AND m.action!='ALLOW' AND NOT EXISTS (SELECT 1 FROM events r WHERE r.kind='reviewed' AND r.decision_id=m.id)
            ORDER BY (m.action='ESCALATE_TO_HUMAN') DESC, m.id ASC LIMIT ?""", (limit,))

    def decisions(self, limit=100, offset=0):
        return self._rows("""SELECT m.id, m.ts, m.source, m.label, m.confidence, m.action, m.pii_types, m.clean_text,
            r.final_action, r.actor, r.note, r.ts AS reviewed_ts FROM events m
            LEFT JOIN events r ON r.kind='reviewed' AND r.decision_id=m.id WHERE m.kind='moderated' ORDER BY m.id DESC LIMIT ? OFFSET ?""", (limit, offset))

    def stats(self):
        r = self._rows("""SELECT COUNT(*) total, SUM(action='ALLOW') allowed, SUM(action='FLAG_FOR_REVIEW') flagged, SUM(action='ESCALATE_TO_HUMAN') escalated,
            AVG(ms) mean_ms, SUM(pii_types!='[]') with_pii FROM events WHERE kind='moderated'""")[0]
        h = self._rows("""SELECT COUNT(*) reviewed, SUM(final_action='ALLOW') human_allowed, SUM(final_action='REMOVE') human_removed,
            SUM(final_action='ESCALATE') human_escalated FROM events WHERE kind='reviewed'""")[0]
        s = {k: (v or 0) for k, v in {**r, **h}.items()}; s["mean_ms"] = round(s["mean_ms"], 2)
        s["pending"] = s["flagged"] + s["escalated"] - s["reviewed"]; return s

    def verify(self):
        prev, n = GENESIS, 0
        for r in self._rows("SELECT * FROM events ORDER BY id"):
            if r["prev_hash"] != prev or r["hash"] != _hash(prev, r): return {"ok": False, "checked": n, "first_bad_id": r["id"], "head": prev}
            prev, n = r["hash"], n + 1
        return {"ok": True, "checked": n, "first_bad_id": None, "head": prev}
