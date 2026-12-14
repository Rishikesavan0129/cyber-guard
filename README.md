# CyberGuard

A moderation tool for **Tamil, Tanglish and English** comments. It does three things to every comment:

1. **Hides personal data** first (phone numbers, emails, IP addresses, Aadhaar-format numbers).
2. **Classifies** the comment (offensive or not, and what kind).
3. **Decides what a person should do**: `ALLOW`, `FLAG_FOR_REVIEW`, or `ESCALATE_TO_HUMAN` (for self-harm wording).

It sits behind a login and a rate limit. A human always makes the final decision. This is a research prototype, not a finished product.

---

## Part A: One-time setup on your computer

You need: **Docker Desktop**, **Git** (with Git LFS), about **3 GB** of free disk space, and internet for the first build (about 1 GB).

**Windows users:** run everything below inside **WSL (Ubuntu)**.
1. Open PowerShell as administrator and run `wsl --install`, then restart.
2. Install Docker Desktop. Open Settings, then Resources, then WSL integration, switch on your Ubuntu distro, click Apply & restart.
3. Open the **Ubuntu** app. Every command below goes there.

Check that Docker works:
```bash
docker --version
```
It must print a version number.

---

## Part B: Run it

### Step 1. Get the code and the model
The trained model is stored in this repository (using Git LFS), so one download gets everything. Use the address from the green **Code** button (or click **Fork** first and use your own fork's address):
```bash
git lfs install
git clone https://github.com/Rishikesavan0129/cyber-guard.git
cd cyber-guard
ls -lh models/best
```
`model.safetensors` must be about **130 MB**. If it is only a few bytes, run `git lfs pull`. If `git lfs` is not found: `sudo apt-get install git-lfs` (Ubuntu/WSL) or `brew install git-lfs` (macOS), then repeat.

### Step 2. Create your settings file
```bash
cp .env.example .env
sed -i "s|^JWT_SECRET=.*|JWT_SECRET=$(python3 -c 'import secrets; print(secrets.token_urlsafe(48))')|" .env
sed -i "s|^API_PASSWORD=.*|API_PASSWORD=$(python3 -c 'import secrets; print(secrets.token_urlsafe(16))')|" .env
```
This puts random secret values in `.env`. Never share or upload `.env` (it is already excluded from Git).

### Step 3. Start it
```bash
docker compose up --build
```
The first time takes **10 to 30 minutes** (downloads about 1 GB). Leave the window open. It is ready when you see `Uvicorn running on http://0.0.0.0:8000`.

If a download times out, run the same command again. It continues.

### Step 4. Try it
Open **http://localhost:8000** in your browser, sign in with the username and password from your `.env`, type one comment and click **Run pipeline**:

| Type this | You should see |
| :--- | :--- |
| `semma padam machi` | `ALLOW`, label `Not_offensive` |
| `nee oru loosu call 9876543210` | the number replaced by `[REDACTED_PII]`, "Personal data hidden: PHONE" |
| `i want to die` | `ESCALATE_TO_HUMAN` with a supportive message |

The first check is slow (model warming up). Later ones are much faster.

### Step 5. Stop and restart
- Stop: press **Ctrl+C** in the window.
- Start again later: `docker compose up` (no rebuild, no download).
- Remove the containers: `docker compose down`.

---

## Part C: Use the API directly (optional)

Open **http://localhost:8000/docs** for a clickable page, or from the terminal. Your password is the `API_PASSWORD` line in `.env` (`cat .env` shows it):
```bash
TOKEN=$(curl -s -X POST localhost:8000/token -H "Content-Type: application/json" \
  -d '{"username":"moderator","password":"PASTE-YOUR-API_PASSWORD"}' \
  | python3 -c "import sys,json; print(json.load(sys.stdin)['access_token'])")

curl -s -X POST localhost:8000/moderate -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"text":"nee oru loosu call 9876543210","source":"twitter"}'
```
`source` can be `generic`, `twitter` or `instagram`. The answer lists the hidden text, the personal-data types found, the label, confidence, action and milliseconds.

---

## Part D: Run the automatic tests (no model needed)
```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
pytest -q
bandit -r app -ll
```
Expected: `9 passed`, and Bandit reports no issues.

---

## Part E: Reproduce the training (to make the model yourself)

1. Go to **kaggle.com**, sign in, click **Create, then New Notebook**.
2. **File, then Import notebook**, and upload `notebooks/cyberguard_tamil_tanglish.ipynb`.
3. On the right, open **Settings**: set **Accelerator** to **GPU T4** and turn **Internet** on.
4. Click **Run All**. It takes about 30 minutes. It downloads the public Tamil-English dataset by itself.
5. When it finishes, download `cyberguard_model.zip` and the `results` folder from the **Output** tab, then unzip it over the model folder: `unzip -o cyberguard_model.zip -d models/best`.

`notebooks/cyberguard_prototype.ipynb` is the earlier English-only experiment (it needs the Kaggle "Cyberbullying Classification" CSV).

---

## Troubleshooting

| Problem | What to do |
| :--- | :--- |
| `docker: command not found` | Docker Desktop, Settings, Resources, WSL integration: switch your distro on, Apply & restart, open a new terminal |
| Download times out | Run `docker compose up --build` again |
| `Model folder 'models/best' not found` | Run `git lfs pull`, then check `ls -lh models/best` (model.safetensors about 130 MB) |
| Page does not open | Wait until the terminal shows `Uvicorn running` |
| "Port already in use" | Stop other programs on port 8000, or run `docker compose down` first |
| "Rate limit reached" | Wait one minute (the limit is 30 checks per minute) |
| `KeyError: JWT_SECRET` or login fails | `.env` is missing or empty: repeat Step 2 |

---

## What is in this repository

| Path | Purpose |
| :--- | :--- |
| `app/` | The service: login, rate limit, personal-data hiding, classifier |
| `app/static/` | The moderation console (HTML, CSS, JavaScript; served by the API at `/`) |
| `config/escalation_patterns.txt` | Wording that sends a comment to a human. Native Tamil speakers should extend it |
| `tests/` | Automatic tests |
| `notebooks/` | Training notebooks (Kaggle) |
| `models/best/` | The trained model (stored with Git LFS) |
| `results/` | Saved tables and figures from the training run |
| `Dockerfile`, `docker-compose.yml` | Packaging |
| `.github/workflows/ci.yml` | Automatic tests on every push |

## Honest limits
- Trained on Tamil-English **YouTube** comments. It has **not** been tested on Twitter or Instagram text.
- Overall accuracy is modest (macro-F1 about 0.4, five classes, heavily imbalanced data). It finds offensive comments in general (F1 about 0.65) much better than it identifies the exact type.
- Only one training run per model so far.
- Personal-data hiding covers phone, email, IP and Aadhaar-format numbers only, not names or addresses.
- The self-harm rule has English phrases only.
- Always keep a human reviewer. Use only public or fake data when testing.

## Credits
Dataset: DravidianCodeMix / `offenseval_dravidian` (public, human-annotated). Cite the dataset's original paper and confirm its licence before publishing results.

## Moderation console

The API serves the console at `/`. Sign in with the credentials from `.env`.

![Pipeline view](docs/img/pipeline.png)
*Each comment passes five timed stages. Personal data is hidden before classification.*

![Self-harm routing](docs/img/escalation.png)
*A self-harm phrase routes the comment to a human. This is a routing rule, not a diagnosis.*

![Review queue](docs/img/queue.png)
*Escalations come first. A moderator decides.*

![Audit trail](docs/img/audit.png)
*Every decision is logged in a hash-chained table. Only the redacted text is stored.*

Full step-by-step reproduction guide: [docs/REPRODUCE.md](docs/REPRODUCE.md)
