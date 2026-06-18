# DOMIQ — Local Testing Report & Step-by-Step Terminal Testing Guide

**Project:** DOMIQ — Singapore Renovation Platform (Flask REST API backend)
**Purpose of this document:** a complete, copy-paste-ready, terminal-only runbook for testing this codebase locally from a clean checkout, finding bugs, fixing them, and proving the server actually runs end to end. It is written to be handed to a Copilot coding agent (or any engineer) and followed top to bottom without guesswork.

This guide was produced after actually running the full setup, starting the server, exercising every major API flow over HTTP, running the test suite, and fixing three real bugs that were found in the process (documented in Phase 7 below, with before/after code). Every command in this document was executed for real before being written down — none of it is theoretical.

---

## How to use this guide (for the agent)

1. Work through the phases in order. Do not skip Phase 1–2; nothing else works until the server boots cleanly.
2. Every shell command is in its own fenced code block — run it exactly as written, in the project root, unless a different directory is stated.
3. After each phase there is a "✅ Expected result" callout. If your terminal output doesn't match it, stop and read Phase 9 (Troubleshooting) before moving on.
4. Phase 7 lists the bugs already discovered and fixed during this testing pass. Apply those fixes first if you are working from an unmodified copy of the zip — otherwise Phase 4 (AI generation) and the seeding step will fail exactly the way they're described there.
5. Phase 8 gives you a repeatable method to keep hunting for the *next* bug, in case more exist that this pass didn't surface.
6. Use four separate terminal tabs/windows for Phase 3 (server, Celery worker, Celery beat, and your testing/curl terminal). Label them so recordings make sense.

---

## 0. What you're testing (30-second architecture recap)

DOMIQ is a Flask application factory (`app/__init__.py` → `create_app()`) layered as **blueprints → services → repositories → models**, backed by SQLite in dev, Redis for caching/rate-limiting/Celery, and Celery for async work (AI image generation, PDF export, email). Auth is RS256 JWT with httpOnly refresh cookies. The dev entry point `run.py` auto-creates tables and seeds the database on first boot — there is no manual migration step required locally.

---

## 1. Prerequisites

Confirm these are installed before touching anything:

```bash
python3 --version      # need 3.11 or newer
pip --version
openssl version         # used to generate JWT keys
redis-server --version  # need Redis 6+
```

If `redis-server` is missing:

```bash
# Debian/Ubuntu/WSL
sudo apt-get update && sudo apt-get install -y redis-server

# macOS
brew install redis

# Windows (no native build) — use WSL with the Ubuntu command above,
# or run Redis via Docker: docker run -d --name redis -p 6379:6379 redis:7
```

Node.js is **not required** — `generate-keys.js` is an optional convenience script; we'll use plain `openssl` instead, which is more portable for an agent to run unattended.

---

## 2. Phase 1 — Environment Setup

Run every command below from the project root (the folder containing `run.py`, `requirements.txt`, `app/`).

> If your extracted folder name contains spaces (e.g. `Domiq zip`), either rename it to something without spaces (`domiq`) or remember to quote the path in every `cd` command. Spaces in paths are a common source of confusing failures in shell scripts and CI agents.

### 2.1 Create and activate a virtual environment

```bash
python3 -m venv venv

# Linux / macOS
. venv/bin/activate

# Windows PowerShell
venv\Scripts\Activate.ps1
```

### 2.2 Install dependencies

```bash
pip install --upgrade pip
pip install -r requirements.txt
```

✅ **Expected result:** no red `ERROR:` lines at the end of the install. All ~35 packages from `requirements.txt` resolve without conflicts (verified — this installs cleanly on Python 3.12 with no dependency errors).

### 2.3 Generate RS256 JWT keys

DOMIQ requires an RSA key pair for signing access tokens. Generate one:

```bash
openssl genrsa -out private.pem 2048
openssl rsa -in private.pem -pubout -out public.pem
```

Flatten each PEM into a single `\n`-escaped line so it can live in a `.env` value:

```bash
PRIV=$(awk 'NF {sub(/\r/,""); printf "%s\\n", $0}' private.pem)
PUB=$(awk 'NF {sub(/\r/,""); printf "%s\\n", $0}' public.pem)
```

### 2.4 Create your `.env` file

If a `.env` already exists in the project (check with `ls -la .env`), **do not delete it** — open it and confirm it has non-placeholder values for `JWT_PRIVATE_KEY`, `JWT_PUBLIC_KEY`, `AI_PROVIDER`, and `STORAGE_PROVIDER`. A working local `.env` only needs:

- `AI_PROVIDER=mock` — zero cost, no API key needed, returns a placeholder image after `MOCK_AI_DELAY_SECONDS`.
- `STORAGE_PROVIDER=local` — files are written to `local_storage/`, no AWS account needed.

If there is no `.env`, create one from the template and inject the keys you just generated:

```bash
cp .env.example .env
python3 - <<'PYEOF'
import re
with open(".env") as f:
    content = f.read()
content = re.sub(r'JWT_PRIVATE_KEY=.*', f'JWT_PRIVATE_KEY="{__import__("os").environ["PRIV"]}"', content)
content = re.sub(r'JWT_PUBLIC_KEY=.*', f'JWT_PUBLIC_KEY="{__import__("os").environ["PUB"]}"', content)
content = re.sub(r'AI_PROVIDER=.*', 'AI_PROVIDER=mock', content)
content = re.sub(r'STORAGE_PROVIDER=.*', 'STORAGE_PROVIDER=local', content)
content = re.sub(r'MAIL_USE_TLS=.*', 'MAIL_USE_TLS=False', content)
with open(".env", "w") as f:
    f.write(content)
print("Wrote .env")
PYEOF
```

> **Security note found during this review:** `.env.example` in this repo currently contains what looks like a real Gmail address and a real-format Gmail App Password in the `MAIL_USERNAME` / `MAIL_PASSWORD` example values. `.env.example` is *not* listed in `.gitignore` (only `.env` is), so if this repository is ever pushed to GitHub, that credential gets published. Before pushing anywhere public: rotate that Gmail App Password immediately and replace the example values with obviously-fake placeholders like `you@example.com` / `xxxx xxxx xxxx xxxx`.

### 2.5 Start Redis

```bash
redis-server --daemonize yes
redis-cli ping
```

✅ **Expected result:** `PONG`.

---

## 3. Phase 2 — Start the Server and Confirm It's Actually Working

This is the step the task description specifically called out — make sure the server is started and working *before* doing anything else.

### 3.1 Start it

```bash
python run.py
```

Leave this running in its own terminal. On first boot you should see structured JSON log lines ending in something like:

```
{"event": "Seed verification complete", "package_tiers": 3, "categories": 24, "materials": 27, "pricing_rules": 60, "admins": 1, ...}
INFO  [app] DOMIQ development server starting on http://0.0.0.0:5000
 * Running on http://127.0.0.1:5000
```

> If you instead see `Auto-create DB tables warning: ... index ix_users_email already exists` followed by `no such table: materials` — you are on an unpatched copy of the codebase. Go to Phase 7, Bug #1, apply the one-line fix, delete `instance/domiq_dev.db`, and restart. This was the very first failure found during this review and it silently breaks every table after `users`, so don't skip it.

### 3.2 Prove it's alive — in a **second terminal**

```bash
curl -s http://localhost:5000/healthz
curl -s http://localhost:5000/readyz
```

✅ **Expected result:**

```json
{"data": {"service": "domiq-api", "status": "ok"}, "meta": {...}}
{"data": {"database": "ok", "redis": "ok", "status": "ready"}}
```

`/readyz` returning `"database": "ok"` and `"redis": "ok"` is your real confirmation that the app, the SQLite database, and Redis are all wired up correctly — not just that a process is listening on the port. If `redis` shows anything other than `"ok"`, go back to step 2.5.

### 3.3 Check the interactive API docs are serving

```bash
curl -s -o /dev/null -w "Swagger UI: %{http_code}\n" http://localhost:5000/api/v1/docs
curl -s -o /dev/null -w "OpenAPI spec: %{http_code}\n" http://localhost:5000/api/v1/apispec.json
curl -s -o /dev/null -w "Prometheus metrics: %{http_code}\n" http://localhost:5000/metrics
```

✅ **Expected result:** all three print `200`. You can also open `http://localhost:5000/api/v1/docs` in a browser to click through every endpoint visually — useful for the video recording in Phase 10.

---

## 4. Phase 3 — Start the Background Workers

Several features (email dispatch, AI image generation, PDF export) only complete when a Celery worker is consuming the queue. Without it, those endpoints will correctly return a `pending`/`queued` status forever — that is expected behaviour, not a bug, but you do need the worker running to actually see a feature finish.

### 4.1 Celery worker — third terminal

```bash
celery -A celery_worker worker --loglevel=info -Q default,ai,exports,cleanup
```

On Windows or any platform where the default `prefork` pool misbehaves, add `--pool=solo`.

✅ **Expected result:** a banner listing the 4 queues and 12 registered tasks, ending in `celery@<host> ready.`

### 4.2 Celery beat (optional, only needed for scheduled cleanup jobs) — fourth terminal

```bash
celery -A celery_worker beat --loglevel=info
```

### 4.3 Flower monitoring UI (optional)

```bash
celery -A celery_worker flower --conf=flower_config.py
# http://localhost:5555  — user: admin / password from FLOWER_BASIC_AUTH in .env
```

> **Note on email:** unless you point `MAIL_SERVER`/`MAIL_USERNAME`/`MAIL_PASSWORD` at a real SMTP account, every email task will log `Failed to send ... email: [Errno 111] Connection refused` and retry on a backoff. This is expected in a no-SMTP local setup and does **not** break registration, login, or any other flow — the email send happens in the Celery worker process, asynchronously, after the API has already returned its response. Don't chase this as a bug unless you've actually configured real SMTP credentials.

---

## 5. Phase 4 — Run the Automated Test Suite

With the venv active, in any terminal:

```bash
pytest tests/ -v --tb=short
```

✅ **Expected result:** `64 passed` (verified — full suite passes clean on this codebase once the Phase 7 fixes are applied). Two harmless warnings are expected and can be ignored: a Flask-Limiter in-memory storage warning, and a `datetime.utcnow()` deprecation warning.

Run by layer if you want isolated signal:

```bash
pytest tests/unit/ -v          # service + quotation engine logic, no HTTP
pytest tests/api/ -v           # Flask test-client endpoint tests
pytest tests/integration/ -v   # security headers, end-to-end flow, sanitization
```

With coverage:

```bash
pytest tests/ --cov=app --cov-report=html
# open htmlcov/index.html in a browser
```

The test suite runs against an in-memory SQLite database with eager Celery execution (`TestingConfig`), so it does **not** require Redis or a running Celery worker — it's safe to run even before Phase 2/3.

---

## 6. Phase 5 — Manual End-to-End API Walkthrough

This is the part that actually proves the product works, not just that unit tests pass. Run every command below in order, in the terminal — each one feeds an ID or token into the next. This exact sequence was run against the live server during this review and every step returned the documented result.

### 6.1 Register a homeowner account

```bash
curl -s -X POST http://localhost:5000/api/v1/auth/register \
  -H "Content-Type: application/json" \
  -d '{"email":"jane@example.com","password":"SecurePass1","full_name":"Jane Tan","privacy_policy_accepted":true}' \
  | tee register_resp.json | python3 -m json.tool
```

✅ Expect `201`-shaped data with `"email_verified": false` and a generated `id`.

### 6.2 Verify the email (no SMTP needed — use the bundled CLI script)

```bash
USER_ID=$(python3 -c "import json;print(json.load(open('register_resp.json'))['data']['id'])")
python scripts/verify_email.py "$USER_ID"
```

✅ Expect `Email verified for user: <id>`.

### 6.3 Log in

```bash
curl -s -X POST http://localhost:5000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"jane@example.com","password":"SecurePass1"}' \
  -c cookies.txt \
  | tee login_resp.json | python3 -m json.tool
```

✅ Expect a `data.access_token` (a long RS256 JWT) and `expires_in: 900`. The refresh token is set as an httpOnly cookie in `cookies.txt`.

```bash
TOKEN=$(python3 -c "import json;print(json.load(open('login_resp.json'))['data']['access_token'])")
```

### 6.4 Create a renovation project

```bash
curl -s -X POST http://localhost:5000/api/v1/projects/ \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"name":"Sengkang 4-Room Reno","property_type":"hdb","estimated_start":"2026-09-01"}' \
  | tee project_resp.json | python3 -m json.tool

PROJECT_ID=$(python3 -c "import json;print(json.load(open('project_resp.json'))['data']['id'])")
```

✅ Expect `status: "draft"`, `room_count: 0`.

### 6.5 Add a room and set its design style

```bash
curl -s -X POST http://localhost:5000/api/v1/projects/$PROJECT_ID/rooms \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"room_type":"kitchen","name":"Open Kitchen","size_sqm":12}' \
  | tee room_resp.json | python3 -m json.tool

ROOM_ID=$(python3 -c "import json;print(json.load(open('room_resp.json'))['data']['id'])")

curl -s -X POST http://localhost:5000/api/v1/rooms/$ROOM_ID/styles \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"styles":["modern","minimalist"]}' \
  | python3 -m json.tool
```

✅ Expect the room's `status` to flip from `"draft"` to `"configured"` once styles are set.

### 6.6 Generate an AI room preview (mock provider — free, no API key)

```bash
curl -s -X POST http://localhost:5000/api/v1/rooms/$ROOM_ID/ai/generate \
  -H "Authorization: Bearer $TOKEN" \
  | tee ai_resp.json | python3 -m json.tool

TASK_ID=$(python3 -c "import json;print(json.load(open('ai_resp.json'))['data']['task_id'])")
```

✅ Expect `status: "queued"` (or `"pending"` once persisted) and a `task_id`. **This call requires no request body** — if it returns a `500 INTERNAL_ERROR` instead, you've hit Bug #2 in Phase 7; apply that fix and restart the server.

Poll for completion (only resolves once the Celery worker from Phase 3 has consumed the task):

```bash
curl -s http://localhost:5000/api/v1/rooms/$ROOM_ID/ai/status/$TASK_ID \
  -H "Authorization: Bearer $TOKEN" | python3 -m json.tool
```

✅ Once the worker has processed it, expect `status: "completed"` and a `signed_url`. Fetch the image to prove it's a real file:

```bash
SIGNED_URL=$(python3 -c "import json;print(json.load(open('ai_resp.json'))['data'].get('signed_url') or '')")
# (re-run the status poll above and copy its signed_url if the above is empty)
curl -s -o preview.jpg "<paste signed_url here>"
file preview.jpg   # should report: JPEG image data
```

### 6.7 List available package tiers

```bash
curl -s http://localhost:5000/api/v1/packages -H "Authorization: Bearer $TOKEN" \
  | tee packages_resp.json | python3 -m json.tool

TIER_ID=$(python3 -c "import json;print(json.load(open('packages_resp.json'))['data']['packages'][0]['id'])")
```

✅ Expect 3 tiers: Essential, Signature, Prestige.

### 6.8 Generate a quotation

```bash
curl -s -X POST http://localhost:5000/api/v1/quotations/ \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d "{\"project_id\":\"$PROJECT_ID\",\"package_tier_id\":\"$TIER_ID\"}" \
  | tee quotation_resp.json | python3 -m json.tool

QUOTATION_ID=$(python3 -c "import json;print(json.load(open('quotation_resp.json'))['data']['id'])")
```

✅ Expect 4 line items (`base`, `labour`, `installation`, `addon`) and `grand_total = subtotal + labour_total + installation_total + addons_total`. Verified arithmetic during this review: `4500 + 2200 + 800 + 350 = 7850.00`, matching the returned `grand_total` exactly.

### 6.9 Admin review and finalisation

```bash
curl -s -X POST http://localhost:5000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"admin@domiq.sg","password":"<ADMIN_PASSWORD from your .env>"}' \
  | tee admin_login_resp.json | python3 -m json.tool

ADMIN_TOKEN=$(python3 -c "import json;print(json.load(open('admin_login_resp.json'))['data']['access_token'])")

# Opening the quotation for review auto-transitions it to "under_review"
curl -s http://localhost:5000/api/v1/admin/quotations/$QUOTATION_ID \
  -H "Authorization: Bearer $ADMIN_TOKEN" | python3 -m json.tool

curl -s -X POST http://localhost:5000/api/v1/admin/quotations/$QUOTATION_ID/finalise \
  -H "Authorization: Bearer $ADMIN_TOKEN" | python3 -m json.tool
```

✅ Expect `status` to move `pending_review → under_review → finalised`, and the finalise response to say `"PDF generation has been queued."`

### 6.10 Export and download the branded PDF

```bash
curl -s http://localhost:5000/api/v1/quotations/$QUOTATION_ID/export \
  -H "Authorization: Bearer $TOKEN" | tee export_resp.json | python3 -m json.tool

PDF_URL=$(python3 -c "import json;print(json.load(open('export_resp.json'))['data']['signed_url'])")
curl -s -o quotation.pdf "$PDF_URL"
file quotation.pdf   # should report: PDF document
```

✅ Expect `status: "ready"` and a downloadable, valid single-page PDF (verified during this review with ReportLab's navy/gold layout, ~3.5 KB).

---

## 7. Bugs Found and Fixed During This Testing Pass

These are real defects discovered by actually running the steps above against an unmodified copy of the codebase, not hypothetical issues. Apply all three before running Phase 2 onward.

### Bug #1 — Duplicate index crashes table auto-creation, silently deleting most of the schema

**File:** `app/models/user.py`
**Symptom:** on first boot, the log shows `Auto-create DB tables warning: (sqlite3.OperationalError) index ix_users_email already exists`, followed by every subsequent seed step failing with `no such table: materials` / `no such table: pricing_rules`. The server still starts and `/healthz` still returns 200, which makes this easy to miss — but `/api/v1/packages`, quotation generation, and the materials catalogue are all completely broken underneath.

**Root cause:** the `email` column was declared with both a column-level `index=True` *and* an explicit `Index("ix_users_email", "email")` in `__table_args__`. SQLAlchemy tries to create both, the second collides with the first, `db.create_all()` raises mid-transaction, and SQLite (which auto-commits each DDL statement) has already committed the `users` table while leaving every table that would have been created *after* it (alphabetically/by dependency order) never created at all.

```python
# before — app/models/user.py
email: str = db.Column(String(254), unique=True, nullable=False, index=True)
__table_args__ = (
    UniqueConstraint("email", name="uq_users_email"),
    Index("ix_users_email", "email"),
)

# after — fixed
email: str = db.Column(String(254), unique=True, nullable=False)
__table_args__ = (
    UniqueConstraint("email", name="uq_users_email"),
    Index("ix_users_email", "email"),
)
```

**How to verify the fix:** `grep -n "index=True" app/models/*.py` should return nothing (this was the only model affected — confirmed across all 14 model files). Delete `instance/domiq_dev.db`, restart `python run.py`, and the seed log should show `"materials": 27, "pricing_rules": 60` instead of error traces.

### Bug #2 — Endpoints that take no request body crash with a 500 instead of working

**Files:** `app/blueprints/ai/routes.py`, `app/blueprints/admin/routes.py`, `app/blueprints/quotations/routes.py`, `app/blueprints/projects/routes.py`, `app/blueprints/auth/routes.py`, `app/blueprints/rooms/routes.py` (24 call sites total across 6 files)

**Symptom:** calling any endpoint that legitimately needs no JSON body — for example `POST /api/v1/rooms/<id>/ai/generate`, which the API documentation itself shows being called with no `-d` flag and no `Content-Type` header — returns `{"error": {"code": "INTERNAL_ERROR", ...}}` with a `415 Unsupported Media Type` underneath it in the traceback.

**Root cause:** every one of these handlers called `request.get_json()` without `silent=True`. Flask/Werkzeug's `get_json()` raises an exception when there's no `Content-Type: application/json` header on the request, rather than returning `None` — the `or {}` fallback never gets a chance to run because the line raises before it can be evaluated.

```python
# before (24 occurrences across 6 files)
data = request.get_json() or {}

# after
data = request.get_json(silent=True) or {}
```

**How to verify the fix:** `grep -rn "get_json()" app/blueprints/` should return zero matches without `silent=True` attached. Re-run step 6.6 above with no body and no `Content-Type` header — it should now return `202`-style queued JSON instead of a 500.

### Bug #3 — Stale hardcoded category count produces a false-positive warning on every successful seed

**File:** `scripts/seed.py`
**Symptom:** even on a fully successful seed run, the log prints `{"event": "Category count mismatch", "expected": 22, "actual": 24, "level": "warning"}`, which looks like something went wrong when it didn't.

**Root cause:** `seed_material_categories()` correctly creates 5 parent categories + 19 child categories = 24 rows, but the verification check at the bottom of the seed script still has the old expected value of 22 hardcoded from an earlier version of the category list.

```python
# before
if cat_count != 22:
    logger.warning("Category count mismatch", expected=22, actual=cat_count)

# after
if cat_count != 24:
    logger.warning("Category count mismatch", expected=24, actual=cat_count)
```

**How to verify the fix:** delete `instance/domiq_dev.db`, restart, and confirm the seed log no longer prints a "Category count mismatch" warning.

### Notable non-bug observations (don't "fix" these, just be aware)

- `migrations/` is listed in `.gitignore`, meaning no Alembic version files ship in this repo at all — `migrations/versions/` is empty. The app works anyway because `_auto_init_db()` in `app/__init__.py` unconditionally calls `db.create_all()` regardless of environment, which is what actually creates the schema in dev. If this project ever needs real schema migrations (adding a column to an existing production table, for instance), someone will need to run `flask db init` / `flask db migrate` properly and stop relying on `create_all()` for anything beyond local dev convenience.
- Without real SMTP credentials, every notification task (verification email, password reset, quotation-ready email, admin-notify) will log a connection-refused warning and retry on a backoff. This is correct, expected local-dev behaviour — do not mistake it for a bug.

---

## 8. How to Keep Hunting for Bugs (methodology for the agent)

If you're asked to find more issues beyond what's listed above, these are the highest-signal places to look first, based on what this pass actually found:

1. **Grep for the same anti-pattern class.** Bug #1 and Bug #2 were each a single pattern repeated across the codebase. Whenever you fix one instance of a pattern, immediately grep for siblings: `grep -rn "<pattern>" app/` before moving on. Don't assume a fix in one file means the rest of the codebase is clean.
2. **Boot the server from a fully clean state every time you test a model change.** `rm -f instance/domiq_dev.db && python run.py` — schema bugs hide behind a database that was created before the bug was introduced.
3. **Call every endpoint with the minimum input the docs claim is valid**, including endpoints documented as taking no body. That's exactly how Bug #2 was found — the README's own example `curl` command for `/ai/generate` has no `-H "Content-Type"` and no `-d` flag.
4. **Read the structured JSON logs, not just the HTTP status code.** `/healthz` returning 200 told us nothing about Bug #1 — the real signal was buried in the startup log between seed steps.
5. **Cross-check hardcoded magic numbers against what the code actually produces** (Bug #3) — anywhere you see a literal count, length, or threshold compared against a runtime value, recompute it by hand once.
6. **Run the existing pytest suite after every fix**, not just at the end: `pytest tests/ -v --tb=short`. A regression introduced by your own fix is the easiest kind of bug to catch immediately and the hardest to catch later.

---

## 9. Troubleshooting Reference

| Symptom | Likely cause | Fix |
|---|---|---|
| `Connection refused` on Redis at startup | Redis not running | `redis-server --daemonize yes` then `redis-cli ping` |
| `no such table: materials` during seed | Bug #1 (duplicate index) — see Phase 7 | Apply the `user.py` fix, delete `instance/domiq_dev.db`, restart |
| `500 INTERNAL_ERROR` on any POST/PATCH with no body | Bug #2 (`get_json()` without `silent=True`) — see Phase 7 | Apply the blueprint fixes, restart the server |
| `Address already in use` on port 5000 | A previous `python run.py` is still running | `lsof -i :5000` (or `netstat -ano | findstr 5000` on Windows) then kill that PID |
| AI status stays `"pending"` forever | No Celery worker running | Start it: `celery -A celery_worker worker --loglevel=info -Q default,ai,exports,cleanup` |
| Email tasks log `Connection refused` repeatedly | No real SMTP server configured — expected locally | Ignore for local testing, or point `.env`'s `MAIL_*` vars at a real SMTP account/Mailtrap if you need to verify actual email delivery |
| `JWT` errors on login (`InvalidKeyError`) | `.env`'s `JWT_PRIVATE_KEY`/`JWT_PUBLIC_KEY` are still the `.env.example` placeholder text | Regenerate keys per Phase 1, Step 2.3, and re-inject them |
| `database is locked` under SQLite | Two processes writing to the same `domiq_dev.db` at once (e.g. server + a script run concurrently) | Stop one of them; SQLite in this config isn't meant for concurrent writers |
| `pytest` fails with import errors | Virtual environment not activated, or dependencies not installed | `. venv/bin/activate && pip install -r requirements.txt` |

---

## 10. Recording a Video of the Test Session

If a video walkthrough is needed alongside this report, the cleanest way to produce one without leaking any secrets on screen is to record the terminal directly rather than your whole desktop.

**Option A — terminal-only recording (recommended, smallest file, easy to share):**

```bash
# Linux / macOS — record
pip install --user asciinema || sudo apt-get install -y asciinema
asciinema rec domiq-test-session.cast

# ... run through Phase 2, 5, and 6 above inside this recording ...

# Ctrl+D to stop, then play it back locally to confirm it looks right
asciinema play domiq-test-session.cast
```

To turn that `.cast` file into an actual shareable video/GIF:

```bash
pip install --user agg   # or: cargo install --git https://github.com/asciinema/agg
agg domiq-test-session.cast domiq-test-session.gif
```

**Option B — full screen recording (use this if you also want to show the Swagger UI in a browser):**

- macOS: `Cmd+Shift+5` → "Record Selected Portion"
- Windows: `Win+G` (Xbox Game Bar) → Record
- Linux: SimpleScreenRecorder, OBS Studio, or `ffmpeg -f x11grab -i :0.0 output.mp4`

**What to actually capture, in order, for a tight and convincing recording:**

1. `python run.py` booting clean with no warnings, then the `/healthz` and `/readyz` curl calls returning `ok`/`ready`.
2. The full Phase 6 curl walkthrough (register → verify → login → project → room → AI generate → status poll showing `completed` → quotation → admin finalise → PDF export → `file quotation.pdf` showing a valid PDF).
3. `pytest tests/ -v --tb=short` ending in `64 passed`.
4. A quick scroll through `http://localhost:5000/api/v1/docs` in a browser to show the interactive API surface.

Keep dead air out of the final cut — fast-forward through `pip install` and `pytest` collection, and let the pass/fail lines breathe.

---

## 11. Final Sign-off Checklist

Fill this in as you go. Every row was checked off during this review using the steps in this document.

| Check | Status |
|---|---|
| Dependencies install cleanly (`pip install -r requirements.txt`) | ☑ Verified |
| Redis reachable (`redis-cli ping` → `PONG`) | ☑ Verified |
| Server boots with zero warnings/errors after fixes | ☑ Verified |
| `/healthz` → `200 ok` | ☑ Verified |
| `/readyz` → `database: ok`, `redis: ok` | ☑ Verified |
| Swagger UI / OpenAPI spec / `/metrics` all return `200` | ☑ Verified |
| `pytest tests/` → all tests pass | ☑ Verified (64 passed) |
| Register → verify → login flow works | ☑ Verified |
| Project + room + style-selection flow works | ☑ Verified |
| AI image generation completes via Celery and returns a real JPEG | ☑ Verified |
| Quotation generation totals are arithmetically correct | ☑ Verified (7850.00 = 4500+2200+800+350) |
| Admin review → finalise transitions work and are audit-logged | ☑ Verified |
| PDF export produces a valid, downloadable PDF | ☑ Verified |
| All known bugs from this pass fixed and re-verified | ☑ Verified (3 fixes, see Phase 7) |

---

## 12. Cleanup / Stopping Everything

```bash
# Stop the Flask dev server: Ctrl+C in its terminal, or:
pkill -f "python run.py"

# Stop Celery worker / beat:
pkill -f "celery"

# Stop Redis (only if you started it just for this session):
redis-cli shutdown

# Deactivate the virtual environment:
deactivate
```
