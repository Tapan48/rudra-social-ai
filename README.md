# Rudra Social AI

**AI-powered social media content and publishing automation.** Businesses describe what they want to say. The app generates the caption, hashtags and call to action with AI and checks them against the business's verified facts. A person reviews and explicitly approves the post. Background jobs then publish it to **Facebook and Instagram**, immediately or on a schedule, with retries and duplicate protection.

| | |
|---|---|
| 🌐 **Live app** | **https://rudra-social-ai.vercel.app** |
| ⚙️ **API docs (OpenAPI)** | https://rudra-social-ai.vercel.app/api/docs |
| 🔑 **Demo login** | Shared privately with the reviewers |
| 🎬 **Demo video** | Shared with the submission email |

> ⚠️ **Publishing uses a clearly labelled MOCK provider.** Nothing is posted to real Facebook or Instagram accounts. The mock behaves like a real API: it adds latency, honours idempotency keys and can inject failures, and it sits behind a provider interface that a Meta Graph API client can implement.

---

## Features

**1. AI content generation**
- Brief form: business, topic, target audience, tone (6 options), platforms and optional extra instructions.
- A **LangGraph** pipeline on **OpenAI** (structured output) writes a title, caption, 8–15 hashtags, a CTA and an image idea.
- **Edit** inline or **regenerate** with steering ("shorter", "mention oat milk"). Every change is stored as a version.
- **Claim validation** prevents unsupported business claims in two layers:
  1. Deterministic rules catch guarantees, health, medical or financial promises, "#1" and ranking claims, unverifiable superlatives, and any price, discount, percentage or statistic missing from the business's **verified facts**.
  2. An LLM compliance reviewer compares each statement with the verified facts.
  - The graph auto-revises once when blocking (high-severity) claims appear. Manual edits are re-validated by the rules.

**2. Approval system**
- Approve, Reject (a reason is required) and Edit. A post can also be submitted for approval.
- **Publishing happens only after explicit approval, and the approval is pinned to a version.** Any edit or regeneration creates a new version and resets the approval.
- A post cannot be approved while it has high-severity claim flags.
- Every action is kept in the approval history, with actor, version and comment, and in the version history.

**3. Publishing and automation**
- Facebook and Instagram, each with its own formatting: Instagram gets the full hashtag block (≤30) and Facebook the top 3.
- Posts publish **immediately** or **on a schedule** (validated: timezone-aware, at least 30s ahead, at most 90 days out), and a schedule can be cancelled.
- **Background jobs** run on **Upstash QStash** in production. The local Docker setup uses a Postgres-polling worker with `SKIP LOCKED`.
- **Automatic retries** use exponential backoff (30s → 2m → 8m). A job fails after 3 attempts, and a failed job can be retried manually.
- **Idempotency** prevents duplicate publishing (see the [design section](#reliability-design)).
- A "Simulate provider failure" switch demonstrates retries live.

**4. Dashboard**
- Totals: total posts, scheduled posts, published posts and failed jobs, plus posts awaiting approval.
- Jobs by status (**Queued, Scheduled, Processing, Published, Failed**), posts by status, a 7-day publish chart, upcoming posts and recent jobs. Refreshes live.
- Post history with filters and search. Job details include attempts, errors, idempotency keys and mock URLs.

---

## Architecture

```
┌──────────────────────┐  /api/* proxy   ┌─────────────────────────────┐
│ Next.js 16 (Vercel)  │ ──────────────▶ │ FastAPI (Vercel Python fn)  │
│ React 19, TanStack Q │                 │  routers → services → ORM   │
└──────────────────────┘                 └──┬─────────┬────────────┬───┘
                                            │         │            │ enqueue(job, notBefore,
                                            ▼         ▼            ▼  dedup id)
                                     Neon Postgres  OpenAI     Upstash QStash
                                     (state, jobs,  (LangGraph     │ signed POST at run_at
                                      history)       pipeline)     ▼
                                            ▲         /api/internal/jobs/{id}/run
                                            └────────── run_job(): claim → publish → record
                                                                   │
                                                                   ▼
                                                     MockSocialProvider (FB / IG)
```

| Layer | Tech |
|---|---|
| Frontend | Next.js 16 (App Router), React 19, TypeScript, Tailwind CSS v4, TanStack Query, Recharts, Sonner |
| Backend | Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic |
| AI | OpenAI (`gpt-4o-mini` by default), LangGraph, LangChain structured output |
| Database | PostgreSQL (Neon in production, Postgres 16 in Docker) |
| Queue | Upstash QStash (production); Postgres polling worker (local); inline (tests) |
| Hosting | Vercel: two projects from this monorepo (`web/`, `api/`) served from **one URL**, because the web app proxies `/api/*` to the API |
| CI | GitHub Actions: ruff, pytest + coverage on Postgres, ESLint, Vitest, next build, gitleaks |

### Repository layout
```
api/                 FastAPI service
  app/ai/            LangGraph pipeline, prompts, rule-based claim validator
  app/queue/         queue backends (qstash/local/inline) + job runner
  app/providers/     publishing provider interface + MOCK provider
  app/services/      approval state machine, publishing, content lifecycle
  app/routers/       auth, businesses, posts, jobs, dashboard, internal
  alembic/           migrations
  worker.py          local background worker
  tests/             pytest suite (48 tests)
web/                 Next.js app (src/app, src/components, src/lib)
docker-compose.yml   Postgres + API + worker + web
```

### Data model
| Table | Purpose |
|---|---|
| `users` | Accounts (bcrypt hashes) |
| `businesses` | Brand profile and **`verified_facts`** (the only claims the AI may make) |
| `posts` | Brief and current content, `status`, `version`, `approved_version`, schedule |
| `post_versions` | Immutable snapshot of every generation, regeneration and edit |
| `approval_events` | Audit trail: submitted, approved, rejected, edited, regenerated, publish requested |
| `publish_jobs` | Durable job state: `status`, `run_at`, `attempts`, `max_attempts`, **unique `idempotency_key`** |
| `job_attempts` | One row per attempt: outcome, error, duration |
| `provider_publications` | Provider-side dedupe ledger keyed by idempotency key |

---

## Reliability design

**Postgres is the source of truth. The queue only triggers work.** Every publish is a `publish_jobs` row, so a lost queue message delays a job but can never lose it.

1. **Approval gate.** `ensure_publishable()` requires `approved_version == version`. Editing after approval returns `409 NOT_APPROVED`.
2. **No duplicate jobs.** `idempotency_key = sha256(post_id:platform:version)` is a `UNIQUE` column. A double-click or a repeated request returns `409 DUPLICATE_PUBLISH`.
3. **Exactly one executor.** A job is claimed with one conditional update:
   `UPDATE publish_jobs SET status='processing', attempts=attempts+1 WHERE id=? AND status IN ('queued','scheduled') AND run_at <= now() RETURNING id`.
   Redelivered QStash messages and concurrent workers get `skipped`. A test runs 5 threads against the same job and gets exactly 1 publish.
4. **Crash safety.** The provider dedupes on the job's idempotency key (a ledger with `ON CONFLICT DO NOTHING`). If a worker dies after the provider accepted a post but before the job was marked published, the retry receives the existing post instead of creating a second one.
5. **Retries.** Transient failures are logged in `job_attempts` and re-enqueued with exponential backoff. After `max_attempts` the job is `failed`. A manual retry adds a fresh attempt budget and keeps the same key.
6. **Sweeper** (`/api/internal/sweep`, run every 5 minutes by a QStash schedule). It releases jobs stuck in `processing` (crashed invocations) and re-enqueues due jobs whose trigger never arrived.
7. **Security.** Internal endpoints accept only a valid **QStash signature** (`Upstash-Signature`, verified against the current and next signing keys) or a cron bearer secret.

## AI pipeline

```
generate ──▶ validate ──(high-severity claims & no revision yet)──▶ revise ──▶ validate
                └──────────────────────────────────────────────────────────────▶ finalize
```
- **generate**: system prompt with compliance rules plus the brief, business profile and verified facts, returning structured output.
- **validate**: rule checks plus an LLM reviewer. The reviewer is best-effort: if it errors, the rules still apply.
- **revise**: rewrites with an explicit list of the offending phrases. It runs at most once.
- **finalize**: normalises and dedupes hashtags and enforces platform limits.
- Errors map to `502 AI_UNAVAILABLE`, or `503 AI_NOT_CONFIGURED` when no key is set.

---

## API overview
All routes are under `/api` and documented at **`/api/docs`**. Errors use a single format:
`{"error": {"code": "NOT_APPROVED", "message": "...", "details": ...}}`.

| Method | Route | |
|---|---|---|
| POST | `/auth/login` · GET `/auth/me` | JWT auth |
| GET/POST/PATCH/DELETE | `/businesses[/{id}]` | Brand profiles and verified facts |
| POST | `/posts/generate` | AI draft (v1) |
| POST | `/posts/{id}/regenerate` | New AI version (optional instruction) |
| PATCH | `/posts/{id}` | Manual edit → new version, approval reset |
| POST | `/posts/{id}/submit` · `/approve` · `/reject` | Approval workflow |
| POST | `/posts/{id}/publish` | `{"mode":"now"}` or `{"mode":"schedule","scheduled_at":"…Z"}` |
| POST | `/posts/{id}/cancel-schedule` | Cancel pending jobs |
| PUT | `/posts/{id}/simulate-failure` | Demo: make the mock provider fail |
| GET | `/posts`, `/posts/{id}` | History (filters, search, pagination) and detail |
| GET | `/jobs`, `/jobs/{id}` · POST `/jobs/{id}/retry` | Job monitoring and manual retry |
| GET | `/dashboard/stats` | Dashboard aggregates |
| POST | `/internal/jobs/{id}/run` · `/internal/sweep` | QStash callbacks (signed) |

---

## Running locally

### Option A: Docker (everything)
```bash
cp .env.example .env          # add OPENAI_API_KEY
docker compose up --build
# web  → http://localhost:3000   (log in with DEMO_EMAIL / DEMO_PASSWORD from .env)
# api  → http://localhost:8000/api/docs
```
Compose runs Postgres, the API (migrates and seeds on start), the **background worker** and the web app.

### Option B: manual
```bash
docker compose up -d db                       # Postgres on localhost:5433
cd api && python3.12 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
cp ../.env.example .env                       # set OPENAI_API_KEY
alembic upgrade head && python -m app.seed
uvicorn app.main:app --reload                 # API on :8000
python worker.py                              # background worker (2nd terminal)
cd ../web && pnpm install && pnpm dev         # web on :3000
```

### Environment variables
| Variable | Where | Description |
|---|---|---|
| `OPENAI_API_KEY` | api | OpenAI key (required for generation) |
| `OPENAI_MODEL` | api | Defaults to `gpt-4o-mini` |
| `DATABASE_URL` | api | Postgres URL (`postgres://` is normalised to psycopg3) |
| `JWT_SECRET` | api | ≥32 characters in production |
| `QUEUE_BACKEND` | api | `qstash` (Vercel), `local` (worker) or `inline` (tests) |
| `QSTASH_TOKEN`, `QSTASH_URL` | api | QStash publishing |
| `QSTASH_CURRENT_SIGNING_KEY`, `QSTASH_NEXT_SIGNING_KEY` | api | Verify QStash callbacks |
| `API_PUBLIC_URL` | api | Public base URL that QStash calls back |
| `DEMO_EMAIL`, `DEMO_PASSWORD` | api | Demo account login created by the seed; re-running setup rotates it |
| `CRON_SECRET` | api | Bearer secret for setup, sweep and cron endpoints |
| `MOCK_FAILURE_RATE` | api | 0–1 random transient failure rate of the mock provider |
| `CORS_ORIGINS` | api | Comma-separated allowed origins |
| `API_PROXY_TARGET` | web | Backend origin that `/api/*` is proxied to (default `http://localhost:8000`) |
| `NEXT_PUBLIC_API_URL` | web | Optional: call the API directly instead of through the proxy (Docker) |

Secrets live only in env vars and gitignored `.env` files. `.env.example` holds placeholders only.

## Tests
```bash
cd api && pytest --cov=app          # 48 tests, ~92% coverage (needs the docker Postgres)
cd web && pnpm test                 # Vitest component tests
```
The backend suite runs against real Postgres, because the queue relies on row locking. OpenAI and QStash are replaced by fakes. It covers auth and isolation, the validation format, the claim validator, LangGraph routing (including the bounded revision), the approval state machine, idempotent publishing (duplicate delivery, concurrent workers, crash after publish), scheduling, retries and backoff, the sweeper, internal endpoint authentication and dashboard aggregates.

CI (GitHub Actions) runs ruff, migrations, pytest with coverage, ESLint, Vitest, the Next.js build and a **gitleaks** secret scan on every PR.

## Deployment (Vercel)
- **`rudra-social-ai`** (the public URL): root `web/`, Next.js. It rewrites `/api/*` to the API project (`API_PROXY_TARGET`), so the browser only ever talks to one origin.
- **`rudra-social-api`**: root `api/`, Vercel's FastAPI preset (`app/main.py`). Neon Postgres and Upstash QStash come from the Vercel Marketplace. QStash calls this origin directly for job callbacks.
- One-time bootstrap: `POST /api/internal/setup` (cron bearer secret) runs Alembic migrations, seeds the demo data and upserts the QStash 5-minute sweeper schedule (sized for the free tier). It is idempotent.
- A Vercel Cron (daily, Hobby plan limit) hits the sweeper as an extra safety net.

## Trade-offs and next steps
- **Mock provider**: the `SocialProvider` interface is ready for a Meta Graph API client (OAuth page tokens, `/{page-id}/feed`, IG container → publish).
- **QStash instead of BullMQ**: Vercel has no long-running workers, so a durable HTTP queue plus Postgres state gives the same guarantees: delays, retries, dedupe and concurrency safety.
- Next: media uploads and AI images, multi-user teams with roles (author vs approver), per-platform caption variants, analytics ingestion, and rate limiting on AI endpoints.
