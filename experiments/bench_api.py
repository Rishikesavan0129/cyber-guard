import json, os, time, urllib.request, urllib.error, statistics, sys
B = "http://localhost:8000"
def post(p, body, tok=None):
    r = urllib.request.Request(B + p, json.dumps(body).encode(), {"Content-Type": "application/json", **({"Authorization": "Bearer " + tok} if tok else {})})
    try: return urllib.request.urlopen(r).status
    except urllib.error.HTTPError as e: return e.code
def token():
    r = urllib.request.Request(B + "/token", json.dumps({"username": os.environ["API_USER"], "password": os.environ["API_PASSWORD"]}).encode(), {"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(r))["access_token"]
T = ["semma padam bro", "nee oru loosu da call 9876543210", "இந்த படம் அருமை", "mokka video delete pannu", "avan mail a@b.com"]
mode = sys.argv[1]; tok = token()
if mode == "limit":
    c = [post("/moderate", {"text": T[0]}, tok) for _ in range(40)]; print({"ok": c.count(200), "429": c.count(429)}); sys.exit()
for i in range(50): post("/moderate", {"text": T[i % 5]}, tok)
ms, err = [], 0; t0 = time.perf_counter()
for i in range(1000):
    a = time.perf_counter(); s = post("/moderate", {"text": T[i % 5]}, tok); ms.append((time.perf_counter() - a) * 1000); err += s != 200
tot = time.perf_counter() - t0; q = statistics.quantiles(ms, n=100)
res = {"n": 1000, "p50_ms": round(q[49], 2), "p95_ms": round(q[94], 2), "req_per_s": round(1000 / tot, 1), "errors": err}
print(res); json.dump(res, open("results/v2/docker_cpu.json", "w"))
