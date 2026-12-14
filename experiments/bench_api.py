"""Benchmark the running CyberGuard container. Usage: python3 experiments/bench_api.py load | limit
Needs API_USER and API_PASSWORD in the environment. 'load' writes results/v2/docker_cpu.json."""
import json, os, sys, time, statistics, urllib.request, urllib.error

B = "http://localhost:8000"


def post(path, body, tok=None):
    h = {"Content-Type": "application/json"}
    if tok:
        h["Authorization"] = "Bearer " + tok
    r = urllib.request.Request(B + path, json.dumps(body).encode(), h)
    try:
        return urllib.request.urlopen(r).status
    except urllib.error.HTTPError as e:
        return e.code


def token():
    r = urllib.request.Request(B + "/token", json.dumps({"username": os.environ["API_USER"], "password": os.environ["API_PASSWORD"]}).encode(),
                               {"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(r))["access_token"]


T = ["semma padam bro", "nee oru loosu da call 9876543210", "இந்த படம் அருமை", "mokka video delete pannu", "avan mail a@b.com"]
mode, tok = sys.argv[1], token()

if mode == "limit":
    codes = [post("/moderate", {"text": T[0]}, tok) for _ in range(40)]
    print({"status_200": codes.count(200), "status_429": codes.count(429)})
    sys.exit()

for i in range(50):                       # warm-up
    post("/moderate", {"text": T[i % 5]}, tok)
ms, errors, t0 = [], 0, time.perf_counter()
for i in range(1000):
    a = time.perf_counter()
    errors += post("/moderate", {"text": T[i % 5]}, tok) != 200
    ms.append((time.perf_counter() - a) * 1000)
total = time.perf_counter() - t0
q = statistics.quantiles(ms, n=100)
res = {"n": 1000, "p50_ms": round(q[49], 2), "p95_ms": round(q[94], 2), "req_per_s": round(1000 / total, 1), "errors": errors}
print(res)
os.makedirs("results/v2", exist_ok=True)
json.dump(res, open("results/v2/docker_cpu.json", "w"))
