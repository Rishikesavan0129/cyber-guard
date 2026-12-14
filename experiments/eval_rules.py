"""Evaluate PII redaction and the escalation rule on the synthetic sets. Writes results/rules/*.csv + summary.json"""
import json, collections, sys
from pathlib import Path
import pandas as pd
from app.pii import redact
from app.pipeline import load_patterns

S, OUT = Path("data/synthetic"), Path("results/rules"); OUT.mkdir(parents=True, exist_ok=True)
rd = lambda f: [json.loads(l) for l in (S / f).read_text(encoding="utf-8").splitlines()]


def pii_eval(rows, style="generic"):
    tp, fp, fn, leaks, total, neg_hide, neg = (collections.Counter() for _ in range(3)), None, None, 0, 0, 0, 0
    tp, fp, fn = collections.Counter(), collections.Counter(), collections.Counter()
    for r in rows:
        out, found = redact(r["text"], style)
        gold = [g[0] for g in r["gold"]]
        if not gold:
            neg += 1; neg_hide += bool(found)
        for t in set(gold) | set(found):
            g, f = gold.count(t), found.count(t)
            tp[t] += min(g, f); fp[t] += max(0, f - g); fn[t] += max(0, g - f)
        for t, v in r["gold"]:
            total += 1; leaks += v in out
    per = pd.DataFrame([{"type": t, "precision": tp[t] / max(1, tp[t] + fp[t]), "recall": tp[t] / max(1, tp[t] + fn[t]),
                         "n_gold": tp[t] + fn[t]} for t in sorted(set(tp) | set(fn) | set(fp))])
    return per, {"leak_rate": leaks / max(1, total), "n_values": total, "false_hide_rate": neg_hide / max(1, neg), "n_negatives": neg}


if __name__ == "__main__":
    s = {}
    per, s["pii_main"] = pii_eval(rd("pii_test.jsonl")); per.to_csv(OUT / "pii_per_type.csv", index=False); print(per.round(3).to_string(index=False))
    ev = rd("pii_evasion.jsonl"); kinds = collections.defaultdict(list)
    for r in ev: kinds[r["kind"]].append(pii_eval([r])[1]["leak_rate"])
    ev_tab = pd.DataFrame([{"evasion": k, "miss_rate": sum(v) / len(v), "n": len(v)} for k, v in kinds.items()]); ev_tab.to_csv(OUT / "pii_evasion.csv", index=False); print(ev_tab.round(3).to_string(index=False))
    pats = load_patterns(); rows = rd("escalation_test.jsonl")
    pred = [int(any(p.search(redact(r["text"])[0]) for p in pats)) for r in rows]
    tp = sum(p and r["gold"] for p, r in zip(pred, rows)); fn = sum((not p) and r["gold"] for p, r in zip(pred, rows))
    fp = sum(p and not r["gold"] for p, r in zip(pred, rows)); tn = len(rows) - tp - fn - fp
    s["escalation"] = {"recall": tp / max(1, tp + fn), "false_trigger_rate": fp / max(1, fp + tn), "tp": tp, "fn": fn, "fp": fp, "tn": tn}
    pd.DataFrame([{**r, "pred": p} for r, p in zip(rows, pred)]).to_csv(OUT / "escalation_detail.csv", index=False)
    print(s["escalation"])
    (OUT / "summary.json").write_text(json.dumps(s, indent=2))
