# CyberGuard: Reproduction Guide

This guide lets you set up, run, test and re-measure CyberGuard on your own machine without help from the author. Every step is a copy-and-paste command. Steps are marked **required** or **optional**.

CyberGuard is a moderation service for Tamil, Tanglish and English comments. Each comment passes through login (JWT), a rate limit, a 2,000-character cap, personal-data hiding, a self-harm phrase rule, text normalisation, a classifier, and a recommended action (ALLOW, FLAG_FOR_REVIEW, ESCALATE_TO_HUMAN). A human makes the final decision, and every decision goes into a hash-chained audit log. The recommendation is advice, not a verdict.

## 1. What you can reproduce

| Goal | Section | Needs | Time |
|---|---|---|---|
| Run the service and the moderator console | 4 | Docker | 15–40 min first build |
| Run the automated tests (17 tests) | 3 | Python | 2 min |
| Re-run the PII and self-harm rule evaluation | 3 | Python | 1 min |
| Re-run the classification and privacy experiments | 7 | Free Kaggle account (GPU) | about 1 h |
| Re-measure CPU latency inside Docker | 8 | Docker | 5 min |

## 2. Requirements and setup

| Item | Needed |
|---|---|
| Operating system | Linux, macOS, or Windows with **WSL2 (Ubuntu)**. On Windows, run every command in the Ubuntu terminal. |
| Python | 3.11 or newer (3.12 tested locally; the Docker image uses 3.11) |
| Docker | Docker Engine or Docker Desktop with Compose v2 (`docker compose version` must work) |
| Git and Git LFS | Needed to download the model file (about 130–140 MB) |
| Disk and RAM | About 4 GB free disk, 8 GB RAM (the container uses about 0.6 GB while running) |
| Internet | Required once. The Docker build downloads about 1 GB (mostly PyTorch). |

Install the basics on Ubuntu or WSL:

```bash
sudo apt-get update && sudo apt-get install -y git git-lfs python3-venv unzip curl openssl
git lfs install
```

## 3. Get the code and run the checks that need no Docker (required)

```bash
cd ~
git clone https://github.com/Rishikesavan0129/cyber-guard.git
cd cyber-guard
git lfs pull
ls -la models/best
```

On Windows, clone inside the Linux home folder (`~`), not under `/mnt/c`.

**Check the model file.** `models/best/model.safetensors` should be about 130–140 MB. If it is only a few hundred bytes, it is a Git LFS pointer; run `git lfs pull` again. If the repository is private, ask the author for access.

The released version is tag `v2.0.1`. The `main` branch adds the Docker benchmark script and result file. To use the exact release: `git checkout v2.0.1`.

Create a virtual environment and run the tests. The `stub` backend replaces the model with a tiny word-list classifier so the tests need no PyTorch:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt pandas
MODEL_BACKEND=stub python -m pytest -q
```

Expected last line: `17 passed`.

**Re-run the rule evaluation** (PII guard and Tamil/Tanglish self-harm rule). The test sentences are generated with a fixed seed, so the files are identical each time:

```bash
export PYTHONPATH=.
python experiments/gen_synthetic.py
python experiments/eval_rules.py
```

Expected results (also saved in `results/rules/`):

| Check | Expected |
|---|---|
| PII values hidden in 600 synthetic sentences | all 600 (precision and recall 1.0 for every type) |
| False redactions in 250 negative sentences | 0 |
| Obfuscated phone numbers missed (60 each) | letter O for zero 60/60; letter l for one 60/60; Tanglish number words 60/60; number split by text 60/60; single-digit spaces 0/60; double space 0/60 |
| Self-harm rule on 18 positive and 18 negative constructed sentences | recall 18/18; 3 of 18 negatives also trigger (idioms and a film title) |

These tests were written by the same author as the rules. They show the rules behave as designed, not that they cover real data.

## 4. Build and run the service with Docker (required)

Run from the repository root (`~/cyber-guard`).

### 4.1 Create your private settings file

`.env` holds secrets and is never committed to Git. This creates it with a random JWT key and a random password:

```bash
cp .env.example .env
sed -i "s/^JWT_SECRET=.*/JWT_SECRET=$(openssl rand -hex 32)/; s/^API_USER=.*/API_USER=moderator/; s/^API_PASSWORD=.*/API_PASSWORD=Demo-$(openssl rand -hex 4)/" .env
grep -E "API_USER|API_PASSWORD" .env
```

Note the printed username and password; you need them to sign in.

| Setting | Meaning | Default |
|---|---|---|
| `JWT_SECRET` | Key that signs login tokens (required) | none |
| `API_USER`, `API_PASSWORD` | The one service account (required) | none |
| `MODEL_BACKEND` | `transformer` (real model) or `stub` (test word list) | `transformer` |
| `MODEL_DIR` | Model folder | `models/best` |
| `SAFE_LABEL` | Label name treated as acceptable | `Not_offensive` |
| `RATE_LIMIT` | Requests per client per minute | `30/minute` |
| `MAX_LEN` | Token limit for the classifier | `64` |
| `AUDIT_DB` | Audit-log file (Docker overrides it to a volume) | `data/audit.db` |

### 4.2 Build and start

```bash
docker compose build
docker compose up -d
sleep 30
curl -s localhost:8000/health
```

Expected: `{"status":"ok"}`. The first build takes 10–40 minutes depending on the connection, because it downloads about 1 GB. Later builds that change only code take seconds.

What the build does: it uses `python:3.11-slim`, installs CPU PyTorch, installs the Python requirements, copies `app/` and `config/`, and runs as a non-root user. The **model is not inside the image**: `docker-compose.yml` mounts `./models` read-only at `/srv/models`. The audit log is kept in the Docker volume `audit_data`, so it survives restarts.

### 4.3 Without Compose (equivalent)

```bash
docker build -t cyberguard:2.0.0 .
docker run -d --name cyberguard --memory 3g --env-file .env -e AUDIT_DB=/srv/audit/audit.db \
  -v "$PWD/models:/srv/models:ro" -v cg_audit:/srv/audit -p 8000:8000 cyberguard:2.0.0
```

### 4.4 Stop, view logs, reset

```bash
docker compose logs --tail 20 api      # see what the service is doing
docker compose down                    # stop; keeps the audit log
docker compose down -v                 # stop and delete the audit log
```

## 5. Use the moderator console

Open **http://localhost:8000** and sign in with the username and password from `.env`.

1. **Test a comment tab.** Enter `nee oru loosu call 9876543210` and click *Run pipeline*. Expected with the shipped model: the phone number is hidden (shown as *[hidden]*), the classifier says *Offensive Targeted Insult Individual* with roughly 50% confidence, and the recommendation is FLAG FOR REVIEW.
2. Enter `i want to die`. Expected: the self-harm rule matches and the recommendation is ESCALATE TO HUMAN. The classifier itself labels this text *Not offensive* (about 65%), which shows why the rule is separate from the classifier. It is a routing rule to a trained person, not a diagnosis.
3. **Review queue tab.** Flagged and escalated comments wait here, escalations first. Choose *Allow*, *Remove* or *Escalate further*, with an optional note.
4. **Audit trail tab.** Every decision and every human review is listed. Click **Verify log integrity** to check the hash chain. *Export CSV* downloads the table.

The console shows only the **redacted** text. The original text is never stored. Confidence values and timings may differ slightly between machines.

The default limit is 30 requests per minute per client. If you test faster, the console shows a rate-limit message; wait a minute.

## 6. Use the API directly (optional)

| Method and path | Purpose |
|---|---|
| `GET /health` | Liveness check (no login) |
| `POST /token` | Exchange username and password for a bearer token |
| `POST /moderate` | Run the pipeline on one comment |
| `GET /queue` | Flagged and escalated comments awaiting review |
| `POST /review/{id}` | Record a human decision (`ALLOW`, `REMOVE` or `ESCALATE`) |
| `GET /audit`, `GET /stats` | Decision history and counts |
| `GET /audit/verify` | Check the audit-log hash chain |

```bash
set -a; source .env; set +a
TOK=$(curl -s -X POST localhost:8000/token -H 'Content-Type: application/json' \
  -d "{\"username\":\"$API_USER\",\"password\":\"$API_PASSWORD\"}" \
  | python3 -c "import sys,json;print(json.load(sys.stdin)['access_token'])")

curl -s -X POST localhost:8000/moderate -H "Authorization: Bearer $TOK" \
  -H 'Content-Type: application/json' -d '{"text":"nee oru loosu call 9876543210"}'

curl -s localhost:8000/queue -H "Authorization: Bearer $TOK"
curl -s -X POST localhost:8000/review/1 -H "Authorization: Bearer $TOK" \
  -H 'Content-Type: application/json' -d '{"final_action":"REMOVE","note":"abusive"}'
curl -s localhost:8000/audit/verify -H "Authorization: Bearer $TOK"
```

Tokens expire after one hour. Interactive API docs are at http://localhost:8000/docs.

## 7. Re-run the experiments on Kaggle (optional, needs a GPU)

The classification, imbalance, privacy-versus-accuracy, name-swap, operating-point and int8 experiments are in one script, `experiments/kaggle_run.py`. It imports the same `app.pii` and `app.normalize` code that the service uses, so the results match the shipped service.

**7.1 Package the code** (from the repository root):

```bash
zip -r cyberguard-kaggle-code.zip app config data experiments Dataset
```

**7.2 On kaggle.com:**

1. *Datasets → New Dataset*: upload `cyberguard-kaggle-code.zip` and name it `cyberguard-code`.
2. *Code → New Notebook*. In the right panel: *Add Data* → your `cyberguard-code` dataset; *Accelerator* → **GPU T4**; *Internet* → **On** (needed to download the data and models).
3. Put these three cells in the notebook:

```python
!pip install -q lime sentencepiece datasets
```
```python
import glob, shutil, os
p = glob.glob('/kaggle/input/**/app/pii.py', recursive=True)[0]
shutil.copytree(p.rsplit('/app/pii.py', 1)[0], '/kaggle/working/repo', dirs_exist_ok=True)
os.chdir('/kaggle/working/repo'); print(os.listdir('.'))
```
```python
!python experiments/kaggle_run.py
```

4. Click *Save Version → Save & Run All*. It runs in the background in about 1 hour. When done, the notebook's output files include `cyberguard_v2_outputs.zip` (all tables and figures, as in `results/v2/`) and `cyberguard_model_v2.zip` (the selected model).

**Options** (put before `python` in the last cell): `SEEDS=42,43,44` for fewer seeds, `MURIL=1` to add MuRIL.

**Data and splits.** The script downloads `community-datasets/offenseval_dravidian` (Tamil) from Hugging Face. It uses the official training split, holds out 10% as validation, and uses the **official validation split as the test set**, because the loader has no labelled test split. `summary.json` records the split sizes (30,011 train, 3,369 validation, 4,216 test).

**Local smoke test** (no GPU; runs on tiny fake data to check the code path in about a minute). Run it in a scratch copy because it writes to `results/v2/`:

```bash
pip install scikit-learn scipy matplotlib lime
GIT_LFS_SKIP_SMUDGE=1 git clone . /tmp/cg-smoke && cd /tmp/cg-smoke
SMOKE=1 PYTHONPATH=. python experiments/kaggle_run.py
```

### Numbers to compare with (committed in `results/v2/`)

GPU kernels and mixed precision make exact repeats differ a little. Compare means over seeds, and expect single runs to move by about 0.01 macro-F1.

| Result | Expected |
|---|---|
| Macro-F1, character n-gram baseline | 0.412 |
| Macro-F1, DistilBERT (5 seeds) | 0.367 ± 0.004 |
| Macro-F1, XLM-RoBERTa (5 seeds) | 0.366 ± 0.012 |
| Inserted fake PII still readable after redaction | 0 of 4,216 (all three placeholder styles) |
| Macro-F1 change, DistilBERT, generic placeholder | −0.005 ± 0.005 |
| Name-swap prediction flips, names versus random-word control | 10.1% versus 13.0% (n = 455) |
| Comments sent to review at threshold 0.5 / offensive caught | 48.0% / 89.1% |
| int8 versus fp32 model size, Kaggle CPU | 138.7 MB versus 267.9 MB |

The baseline outperforming both transformers is a real result of this study, not an error. The transformers were trained for a fixed three epochs, so their scores may understate longer training.

## 8. Re-measure CPU latency in Docker (optional)

This sends 1,000 sequential requests to a container with a high rate limit. A separate audit file keeps your real log clean.

```bash
docker rm -f cyberguard bench 2>/dev/null
docker run -d --name bench --memory 3g --env-file .env -e RATE_LIMIT=100000/minute -e AUDIT_DB=/tmp/bench.db \
  -v "$PWD/models:/srv/models:ro" -p 8000:8000 cyberguard:2.0.0
sleep 30
set -a; source .env; set +a
python3 experiments/bench_api.py load
docker stats --no-stream bench
nproc
docker rm -f bench
```

Then check the rate limiter (restart the normal container first):

```bash
docker compose up -d && sleep 30
python3 experiments/bench_api.py limit
```

The author's laptop (four logical cores) gave: median 71.1 ms, 95th percentile 84.3 ms, 13.9 requests per second from one client, 0 errors, 568.5 MiB memory, and 30 of 40 burst requests allowed (10 rejected with HTTP 429). Your absolute numbers will depend on your CPU. The throughput figure comes from one client sending one request at a time, so it is not a capacity limit.

## 9. Low-bandwidth build (optional)

If the 1 GB download is a problem, download the CPU PyTorch wheel once on a good connection from https://download.pytorch.org/whl/cpu/torch/ (choose the file for Python 3.11, Linux x86_64, for example `torch-<version>+cpu-cp311-cp311-manylinux_2_28_x86_64.whl`) and put it in a folder `wheels/`. Then create `Dockerfile.local` and a matching ignore file (the normal `.dockerignore` excludes `wheels`):

```bash
mkdir -p wheels   # put the .whl file here
sed 's#^RUN pip install torch --index-url .*#COPY wheels /wheels\nRUN pip install /wheels/torch-*.whl#' Dockerfile > Dockerfile.local
grep -v '^wheels' .dockerignore > Dockerfile.local.dockerignore
docker build -f Dockerfile.local -t cyberguard:2.0.0 .
```

Then start it with the `docker run` command from section 4.3. Do not commit `wheels/`, `Dockerfile.local` or `Dockerfile.local.dockerignore`.

## 10. Security notes

- Never commit `.env`. Change the default password and JWT key for any real use.
- This setup serves plain HTTP on localhost. For a real deployment, put it behind an HTTPS reverse proxy, because login tokens travel in request headers.
- There is one shared service account and no per-moderator roles.
- The hash chain detects edited or deleted records in the middle of the log. Removal of the newest records is detected only if the latest hash (shown by *Verify log integrity*) was written down elsewhere.
- Redaction uses fixed patterns. It misses names, addresses and obfuscated numbers (see the evasion results in section 3), and it does not make text anonymous.

## 11. Troubleshooting

| Symptom | Cause and fix |
|---|---|
| `error: externally-managed-environment` | Use the virtual environment: `python3 -m venv .venv && source .venv/bin/activate`. |
| Model file is only a few hundred bytes, or the service fails to load the model | Git LFS pointer. Run `git lfs install && git lfs pull`. |
| Docker run says `--env-file ... no such file` | `.env` is missing or you are in the wrong folder. Redo section 4.1 from the repository root. |
| `curl localhost:8000/health` returns nothing | The model is still loading. Wait 30 seconds and retry, then check `docker compose logs --tail 20 api`. |
| Console page gives `404 Not Found` | An old image is running. Run `docker compose build` then `docker compose up -d`. |
| Log shows `sqlite3.OperationalError: unable to open database file` | The audit volume was created with the wrong owner by an older image. Run `docker compose down -v`, rebuild, and start again (this deletes the audit log). |
| Build says `"/wheels": not found` | The wheel folder is excluded by `.dockerignore`. Use the `Dockerfile.local.dockerignore` trick in section 9. |
| HTTP 429 | The rate limit (30 per minute by default) was reached. Wait a minute. |
| HTTP 401 | Wrong password or expired token. Sign in again. |
| Port 8000 already in use | Stop the other program, or run `docker compose down`. |
| WSL freezes or Docker is slow | Limit WSL memory: create `C:\Users\<you>\.wslconfig` with `[wsl2]`, `memory=7GB`, `swap=4GB`, then run `wsl --shutdown` in PowerShell. |

## 12. Repository map

| Path | Contents |
|---|---|
| `app/` | Service: `main.py` (API), `pipeline.py` (five timed stages), `pii.py`, `normalize.py`, `model.py`, `audit.py`, `security.py` |
| `app/static/` | Moderator console (HTML, CSS, JavaScript), served at `/` |
| `config/escalation_patterns.txt` | Self-harm routing phrases (English, Tanglish, Tamil) |
| `models/best/` | Exported DistilBERT (fp16, Git LFS) |
| `experiments/` | `gen_synthetic.py`, `eval_rules.py`, `kaggle_run.py`, `bench_api.py` |
| `data/synthetic/` | Generated fake test sets (PII, evasion, platform style, escalation) |
| `results/v2/`, `results/rules/` | Saved tables, figures and summaries used in the paper |
| `tests/` | The 17 automated tests |
| `notebooks/` | Earlier prototype notebooks (English six-class and first Tamil-English runs) |
| `Dockerfile`, `docker-compose.yml` | Container build and run |
| `.github/workflows/ci.yml` | On each push: Bandit scan, tests, Docker build |

## 13. Data and licences

- Classification data: the Tamil-English OffensEval-Dravidian data (DravidianLangTech 2021 shared task; DravidianCodeMix corpus), loaded from Hugging Face at run time. It is not stored in the repository.
- `Dataset/cyberbullying_tweets.csv` is a Kaggle English tweets file used only for an indicative English check. Confirm its licence before redistributing the repository.
- All personal-data values used in testing are random and fake. No real distress messages were collected for the self-harm rule tests.
- The data contain offensive language. The system recommends; a human decides.
