# Build Plan: AI Social Media Content & Publishing Automation Platform
**RUDRA Omniverse technical assessment**


---

## 0. Context

| Item | Detail |
|---|---|
| Source | Technical assessment email from the RUDRA Omniverse recruitment team |
| Received | 2026-12-11 11:30 UTC |
| **Deadline** | **2026-12-12 ~11:30 UTC (5:00 PM IST)**, about 12h after planning |
| Goal | A deployed web app where a business generates social posts with AI, approves them, and publishes them to Facebook and Instagram (a mock provider is allowed) either immediately or on a schedule. Publishing runs as background jobs with retries and idempotency. A dashboard shows the results. |
| Must submit | Live URL (mandatory), GitHub repo, README, demo login, screen recording. Reply on the same email thread. |
| Evaluated on | Working AI, architecture and code quality, background reliability, DB design, UI/UX and creativity, deployment and tests |

### Decisions made
- **Backend:** Python 3.12 + FastAPI + SQLAlchemy 2 + Alembic + Pydantic v2
- **AI:** OpenAI, orchestrated with LangGraph
- **Frontend:** Next.js (App Router) + TypeScript + Tailwind + shadcn/ui + TanStack Query
- **Hosting:** Vercel only (two projects from one monorepo: `web/` and `api/`)
- **Database:** Postgres on Neon, added through the Vercel Marketplace
- **Queue:** Upstash QStash, added through the Vercel Marketplace. It stands in for BullMQ because Vercel cannot run long-running workers.
- **Repo:** new public GitHub repo created with `gh`

---

## 1. System Architecture

```
 Next.js (Vercel: web) ──HTTPS/JWT──▶ FastAPI (Vercel: api, serverless)
                                         │        │            │
                                         ▼        ▼            ▼
                                   Neon Postgres  OpenAI   QStash (queue)
                                   (source of     (LangGraph   │ delayed / retried
                                    truth, jobs)   graph)      │ signed HTTP calls
                                         ▲                     ▼
                                         └── /api/internal/jobs/{id}/run ──▶ MockSocialProvider (FB / IG)
```

**How a job flows through the system**
1. A user approves a post and chooses Publish now or Schedule. The API creates one `publish_job` per platform, and each job gets a unique `idempotency_key`.
2. The API enqueues the job to QStash, setting `notBefore` to the scheduled time and using `Upstash-Deduplication-Id` = idempotency_key.
3. QStash calls the signed `/internal/jobs/{id}/run` endpoint. The worker atomically claims the job with `UPDATE … SET status='processing' WHERE id=? AND status IN ('queued','scheduled') RETURNING *`, so a duplicate delivery claims nothing and becomes a no-op.
4. The provider publishes the post, which also dedupes on the key. The job is then marked `published` with an `external_id`.
5. If publishing fails, the worker increments `attempts`, applies exponential backoff (30s, 2m, 8m) and re-enqueues the job. After `max_attempts` (3) the job is marked `failed`. A manual Retry button re-enqueues it.
6. **Sweeper:** a QStash schedule runs `/internal/sweep` every minute and re-enqueues overdue or stuck jobs. Stuck means `processing` for more than 5 minutes.
7. **Local and Docker runs:** `QUEUE_BACKEND=local` makes `worker.py` poll Postgres with `FOR UPDATE SKIP LOCKED` and call the same `run_job()`.

---

## 2. Repository Structure

```
rudra/
├── plan.md
├── README.md
├── docker-compose.yml          # postgres, api, worker, web
├── .env.example
├── .github/workflows/ci.yml    # pytest + web lint/build
├── api/
│   ├── vercel.json             # FastAPI preset: app/main.py is the entrypoint
│   ├── vercel.json
│   ├── requirements.txt
│   ├── Dockerfile
│   ├── alembic/ + alembic.ini
│   ├── app/
│   │   ├── main.py             # app factory, CORS, error handlers
│   │   ├── config.py           # pydantic-settings (env vars)
│   │   ├── db.py               # engine (NullPool), session dependency
│   │   ├── models.py           # SQLAlchemy models
│   │   ├── schemas.py          # Pydantic request/response models
│   │   ├── auth.py             # JWT + password hashing
│   │   ├── errors.py           # AppError + uniform error envelope
│   │   ├── routers/            # auth, businesses, posts, publish, jobs, dashboard, internal
│   │   ├── services/           # post_service, approval_service, publish_service
│   │   ├── ai/                 # graph.py, prompts.py, claim_validator.py
│   │   ├── queue/              # base.py, qstash.py, local.py, runner.py (run_job)
│   │   ├── providers/          # base.py, mock.py
│   │   └── seed.py             # demo user + demo business
│   ├── worker.py               # local polling worker
│   └── tests/
└── web/
    ├── Dockerfile
    ├── src/app/                # (auth)/login, dashboard, posts, posts/new, posts/[id], jobs, businesses
    ├── src/components/         # StatCard, StatusBadge, PostPreviewCard, ApprovalTimeline, ...
    └── src/lib/                # api client, types, auth
```

---

## 3. Implementation Parts

Each part lists its **Tasks**, what it delivers (**Output**) and the condition that marks it complete (**Done when**).

### Part 1: Project Scaffold & Infrastructure (≈45 min)
**Tasks**
- Run `git init`, add `.gitignore` and `.env.example`, and create the monorepo folders.
- Scaffold FastAPI with `config.py` (pydantic-settings) and `GET /api/health`.
- Scaffold Next.js with TS, Tailwind and shadcn/ui.
- Write `docker-compose.yml` with services postgres:16, api, worker and web, plus a Dockerfile for each.

**Output:** a skeleton that runs.
**Done when:** `docker compose up` serves the web page and `/api/health` returns `{status:"ok", db:"ok"}`.

### Part 2: Database Design & Migrations (≈45 min)
**Tables**
| Table | Key columns |
|---|---|
| `users` | id, email (unique), password_hash, name, created_at |
| `businesses` | id, owner_id, name, industry, description, website, **verified_facts** (jsonb: claims the business may make), default_tone |
| `posts` | id, business_id, topic, audience, tone, platforms[], caption, hashtags[], cta, **status** (draft · pending_approval · approved · rejected · scheduled · publishing · published · partially_failed · failed), **version**, claim_flags (jsonb), scheduled_at, created_by, timestamps |
| `post_versions` | id, post_id, version, caption, hashtags, cta, source (ai_generated · ai_regenerated · user_edit), created_at |
| `approval_events` | id, post_id, version, action (submitted · approved · rejected · edited), actor_id, comment, created_at |
| `publish_jobs` | id, post_id, platform (facebook · instagram), **status** (queued · scheduled · processing · published · failed), run_at, attempts, max_attempts, **idempotency_key (unique)**, external_id, last_error, queue_message_id, timestamps |
| `job_attempts` | id, job_id, attempt_no, started_at, finished_at, outcome, error |

**Indexes:** `publish_jobs(status, run_at)`, `posts(business_id, status)`.
**Done when:** `alembic upgrade head` runs cleanly and `seed.py` creates the demo user and the demo business ("Brew & Bean Café").

### Part 3: Backend Core: Auth, Validation, Errors, CRUD (≈1 h)
**Tasks**
- JWT login (`POST /api/auth/login`, `GET /api/auth/me`) with bcrypt hashing.
- A uniform error envelope `{error:{code,message,details}}` covering validation, 404, 409 and 422 errors.
- Businesses CRUD, including editing `verified_facts`.
- Posts list, filtered by status, business and platform, and paginated. Post detail includes versions, approval history and jobs.

**Done when:** every endpoint is covered by OpenAPI docs at `/api/docs`, and requests without a token get 401.

### Part 4: AI Content Generation (LangGraph + OpenAI) (≈1.5 h)
**Graph:** `generate → validate_claims → [revise → validate_claims] (max 1 loop) → finalize`
- **generate:** structured output (a Pydantic model) with `caption`, `hashtags[]` and `cta`, varied per platform: Instagram is hashtag-heavy and visual, Facebook is more conversational. The prompt includes business details, topic, audience, tone and the verified facts.
- **validate_claims** runs two checks:
  1. A rule pass that flags superlatives and guarantees ("#1", "best in", "guaranteed", "100%", "cure", "clinically proven"), plus any number, price or percent that is not in `verified_facts`.
  2. An LLM judge that compares each claim with `verified_facts` and returns `flags[]` of `{text, reason, severity}`.
- **revise:** rewrites to drop high-severity claims while keeping the tone.
- Endpoints:
  - `POST /posts/generate` creates a draft and its first version.
  - `POST /posts/{id}/regenerate` takes an optional instruction such as "make it shorter".
  - `PATCH /posts/{id}` handles a manual edit: it creates a new version, re-runs the rule validator and resets the approval.
- Platform limits: Instagram allows 2200 characters and 30 hashtags; Facebook is capped at 5000 characters.
- `OPENAI_MODEL` is set in env (default `gpt-4o-mini`). Timeouts return a clean 502 `AI_UNAVAILABLE` error.

**Done when:** a real generation returns content in under 10s, and a prompt asking for "guaranteed weight loss" comes back with flags in the UI data.

### Part 5: Approval Workflow (≈45 min)
**State rules,** enforced in `approval_service` and returning 409 on invalid transitions:
- `draft → pending_approval` (submit)
- `pending_approval → approved | rejected`
- Any edit or regenerate takes the post back to `draft` and raises the version, so the old approval no longer applies.
- Approving is blocked while unresolved **high**-severity claim flags exist. The UI shows the reason.
- Each action writes an `approval_events` row with actor, version and comment.

**Done when:** publishing an unapproved post, or a post edited after approval, returns 409 `NOT_APPROVED`.

### Part 6: Publishing, Queue & Worker (≈2 h)
**Tasks**
- `POST /posts/{id}/publish` takes `{mode:"now"|"schedule", scheduled_at?, platforms?}`. It validates that the post is approved and that `scheduled_at` is in the future and less than 90 days out. It creates the jobs and enqueues them.
- A `QueueBackend` interface with two implementations, `QStashQueue` and `LocalQueue`, chosen by `QUEUE_BACKEND`.
- `runner.run_job(job_id)` handles the atomic claim, the provider call, the attempt log, success or backoff re-enqueue, and terminal `failed`. It then rolls the post status up to published, partially_failed or failed.
- `POST /internal/jobs/{id}/run` requires a valid QStash signature (`Receiver.verify`).
- `POST /internal/sweep` re-enqueues jobs that are due but were never triggered, or that have been stuck in `processing` too long.
- `POST /jobs/{id}/retry` resets a failed job and enqueues it with a fresh attempt budget, keeping the same idempotency key.
- `MockSocialProvider` is labelled "MOCK" everywhere. It simulates 0.5–1.5s of latency, uses a configurable `MOCK_FAILURE_RATE`, and honours a per-post "simulate failure" toggle for the demo. It keeps an in-DB record of published keys so it never publishes the same key twice.
- `worker.py` is the local polling loop, running every 2s with `SKIP LOCKED`.

**Done when:**
- A post scheduled 2 minutes out publishes by itself.
- A forced failure shows 3 attempts with backoff, then `Failed`.
- Calling `run` twice produces exactly one publish.

### Part 7: Dashboard & Jobs API (≈30 min)
- `GET /dashboard/stats` returns total, scheduled, published and failed posts, job counts by status, a 7-day publish trend and upcoming scheduled posts.
- `GET /jobs` is filterable and includes attempts. `GET /jobs/{id}` includes the attempt log.

**Done when:** the numbers match the DB state in tests.

### Part 8: Frontend (≈2.5 h)
| Page | Contents |
|---|---|
| Login | Demo credentials prefilled, plus a "Use demo account" button |
| Dashboard | Stat cards (Total, Scheduled, Published, Failed), status donut, 7-day trend, upcoming schedule, recent jobs. Polls every 5s. |
| New Post | Business picker; topic, audience, tone and platforms form; generate. Shows live FB and IG preview cards, claim-flag warnings, an inline editor, and regenerate with an instruction. Ends with Submit for approval. |
| Post Detail | Version history with a diff, approval timeline, Approve/Reject (with comment), Edit, Publish now or Schedule (datetime picker), per-platform job cards with a status badge (Queued, Scheduled, Processing, Published, Failed), attempts, last error and Retry. Includes the "Simulate failure" toggle. |
| Posts | Table with status filters and search |
| Jobs | Job list with attempt log drawer |
| Businesses | Edit profile and **verified facts** (these feed the claim validator) |

- Toasts, loading skeletons and empty states. A visible "MOCK PUBLISHER" badge. Responsive layout.

**Done when:** the full flow works in the browser with no console errors, and `next build` passes.

### Part 9: Automated Tests & CI (≈1 h)
**pytest,** run against Postgres in CI with OpenAI and QStash mocked:
1. Auth is required, and login works.
2. Validation: a past `scheduled_at` returns 422, a bad tone returns 422, and an Instagram post with more than 30 hashtags returns 422.
3. Approval: publishing an unapproved post returns 409, and editing an approved post resets it to draft.
4. Claim validator: unsupported claims get flagged, and verified facts pass.
5. **Idempotency:** `run_job` called twice, or two concurrent claims, produce one provider call.
6. **Retries:** the provider fails twice and then succeeds, giving `published` with 3 attempts. If it always fails, the job ends `failed` and a manual retry works.
7. The internal endpoint rejects a bad QStash signature.
8. Dashboard stats are correct.

**Web:** `lint` + `build` in CI, plus 2–3 vitest component tests for StatusBadge and PostPreview.
**CI:** `.github/workflows/ci.yml` with a postgres service.
**Done when:** CI is green.

### Part 10: Deployment on Vercel (≈1.5 h)
1. The repo already exists from Part 1 (see 3A). Link the Vercel projects to it so that every merge to `main` auto-deploys.
2. **Vercel project `rudra-api`** (root `api/`, Python runtime):
   - Add the Neon Postgres and Upstash QStash integrations.
   - Env: `DATABASE_URL`, `OPENAI_API_KEY`, `OPENAI_MODEL`, `JWT_SECRET`, `QUEUE_BACKEND=qstash`, `QSTASH_TOKEN`, `QSTASH_CURRENT_SIGNING_KEY`, `QSTASH_NEXT_SIGNING_KEY`, `API_PUBLIC_URL`, `CORS_ORIGINS`, `MOCK_FAILURE_RATE`.
   - Run `alembic upgrade head` and `seed.py` against Neon.
3. **Vercel project `rudra-web`** (root `web/`): set `NEXT_PUBLIC_API_URL`.
4. Create a QStash schedule that hits `/api/internal/sweep` every minute.
5. Smoke-test the full flow on the live URLs and check the Vercel runtime logs.

**Done when:** the live URL passes the full verification checklist below.

### Part 11: Documentation, Demo & Submission (≈1 h)
- **README:** overview, feature list, architecture diagram, data model, queue, retry and idempotency design, AI graph and claim validation, local setup (Docker and manual), env var table, tests, deployment steps, demo credentials, the mock-provider disclaimer, trade-offs and next steps (real Meta Graph API, multi-tenant, media uploads).
- **Demo video (user records, about 3 minutes):** login → dashboard → generate → flagged claim → edit → approve → publish now → schedule → forced failure with retries → retry → dashboard updates.
- **Reply email:** I **draft** a reply (not send it) on the original assessment email thread with the live URL, repo, demo credentials and video link. The user reviews and sends it.

---

## 3A. Git Workflow: one branch and one PR per part

**Repo setup (start of Part 1)**
- Run `git init -b main` and make an initial commit with `.gitignore`, `plan.md`, `README` stub and `.gitleaks.toml`.
- Run `gh repo create Tapan48/rudra-social-ai --public --source . --remote origin`, then push `main`.
- `.gitignore` must cover `.env`, `.env.*` (except `.env.example`), `*.key`, `*.pem`, `node_modules/`, `.next/`, `__pycache__/`, `.venv/`, `.vercel/` and `*.db`.

**Per part (Parts 1–11):**
```
git checkout main && git pull
git checkout -b feat/<part-slug>        # e.g. feat/scaffold, feat/db-schema, feat/auth-crud,
                                        # feat/ai-generation, feat/approval-workflow, feat/publish-queue,
                                        # feat/dashboard-api, feat/frontend, test/ci, chore/deploy-vercel, docs/readme
# small, logical Conventional Commits as work progresses, e.g.
#   feat(api): add publish_jobs model and migration
#   feat(ai): add LangGraph generate→validate→revise graph
#   test(queue): cover idempotent job execution
# NO Co-Authored-By / AI attribution trailers in commits; PR bodies carry no "Generated with Claude Code" footer
<SECRET SCAN — see below>   # must pass before every push
git push -u origin feat/<part-slug>
gh pr create --base main --title "<Part N: …>" --body "<summary, changes, how tested>"
# wait for CI checks (after Part 9 exists) → green
gh pr merge --squash          # keep the feature branch: never pass --delete-branch, never `git branch -d`/`push --delete`
```
In practice the frontend (Part 8) may be split into 2–3 PRs (`feat/web-shell-auth`, `feat/web-posts`, `feat/web-dashboard`) to keep each diff reviewable.

## 3B. Secrets Handling & Pre-push Security Scan

**OpenAI key source:** `OPENAI_API_KEY` from a local, gitignored `.env` file in another of the author's projects.
- A shell `grep`/`cut` copies it straight into `rudra/api/.env`, which is gitignored. The value is **never printed**, echoed or written into any tracked file.
- For production it is piped into Vercel with `vercel env add OPENAI_API_KEY production < <(…)`, so it never appears in the terminal output.
- `.env.example` lists only variable names with empty or placeholder values.

**Scan gate, run before every `git push`:**
1. `gitleaks git --redact -v .` scans the full commit history of the branch.
2. `gitleaks dir --redact .` scans the working tree, including untracked files.
3. `git ls-files | grep -Ei '(\.env$|\.env\.|\.pem$|\.key$|id_rsa|credentials|secret)' | grep -v '.env.example'` must return nothing.
4. `git grep -nE 'sk-[A-Za-z0-9_-]{20,}|postgres(ql)?://[^ ]+:[^ ]+@|QSTASH_(TOKEN|.*SIGNING_KEY)=.+'` must return nothing in tracked files.
5. Review `git diff main...HEAD --stat` for unexpected files such as uploads, DB dumps or `.vercel/`.

If any check fires, stop and do not push. Fix the problem, and rewrite the branch history if a secret was committed. Nothing has been pushed at that point, so this is safe.

Extra protection:
- A `.pre-commit-config.yaml` gitleaks hook, installed locally.
- A `gitleaks` job in CI that runs on every PR.

---

## 4. Timeline (≈12 h budget)
| Time | Parts |
|---|---|
| 0:00–1:30 | Part 1, Part 2 |
| 1:30–2:30 | Part 3 |
| 2:30–4:00 | Part 4 |
| 4:00–6:15 | Part 5, Part 6, Part 7 |
| 6:15–8:45 | Part 8 |
| 8:45–9:45 | Part 9 |
| 9:45–11:00 | Part 10 (**deploy early:** a first skeleton deploy after Part 3 de-risks Vercel) |
| 11:00–12:00 | Part 11 + buffer |

**Cut first if behind:** vitest tests, version diff view, 7-day trend chart, the LLM judge (keep the rule-based validator).

## 5. What the user must provide
- `OPENAI_API_KEY`: taken from a local env file (see 3B)
- Vercel login (CLI is installed), with the Neon and Upstash QStash integrations enabled on the account
- `gh`: already logged in as **Tapan48** ✓, and `gitleaks` is installed ✓
- Recording the demo video, and the final OK to send the reply email

## 6. Risks & Mitigations
| Risk | Mitigation |
|---|---|
| Vercel Python cold starts or bundle size (LangGraph) | Keep dependencies lean and use `NullPool` with the pooled Neon URL. Fall back to plain OpenAI SDK structured output if the bundle is too big. |
| No persistent worker on Vercel | QStash triggers, Postgres is the job state, and the per-minute sweeper is the safety net |
| QStash duplicate delivery | Atomic DB claim, a unique idempotency key and provider-side dedupe |
| Deadline | Deploy the skeleton early and follow the cut list above |

## 7. Verification Checklist (final)
- [ ] `docker compose up` runs the full flow locally
- [ ] `pytest` is green locally and in CI
- [ ] Live: login with the demo credentials works
- [ ] Live: generation uses real OpenAI, and the claim flag appears for an unsupported claim
- [ ] Live: edit, approve and publish now reach Published for FB and IG within seconds
- [ ] Live: a post scheduled +2 min publishes automatically
- [ ] Live: simulated failure shows 3 attempts, then Failed, then a manual Retry reaches Published
- [ ] Re-sending the same QStash message does not double-publish
- [ ] Dashboard counts are correct
- [ ] README, repo link, video and drafted reply are ready
- [ ] Every part merged to `main` through its own PR. `gitleaks git` across the full `main` history is clean, and no `.env` or key files are tracked.
