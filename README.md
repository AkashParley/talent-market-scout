# Scout

[**Open the live app**](https://scout-talent-market.onrender.com/) · [**Watch the walkthrough (2:08)**](https://drive.google.com/file/d/1Rhvb1DlKc2-IEg3ccF1HzbZztCa9W_31/view) · [Design write-up](docs/writeup.md) · [Sample runs](samples/)

Scout turns a hiring request into a market brief with links to the job postings behind each finding.

Try **Engineer, Berlin** in the public preview to see Scout ask a clarifying question. Open either sample brief to explore recorded Groq and Adzuna results without an access code. New Groq and Adzuna searches require a private code to protect the trial quota.

![Research and recorded briefs](docs/scout-desktop.png)

[Mobile preview](docs/scout-mobile.png) · [Report preview](docs/scout-report.png) · [Capacity test results](docs/scalability.md)

## Run locally

Requires Node 20.20+ and Python 3.14 with uv.
Run each block in its own terminal from the repository root.

```sh
cd backend
uv venv --python 3.14
uv pip install -r requirements.txt
cp -n .env.example .env
.venv/bin/python -m uvicorn main:app --port 8011
```

```sh
cd frontend
npm ci
npm run dev -- --port 5174
```

Open http://localhost:5174 and try **Engineer, Berlin**. Replace the request with
**Product Engineer, Berlin** to resume. The preview uses simple rules and matches
title and location phrases against one page of Arbeitnow listings. Counts change
and do not measure the entire market.

For live searches, set ADZUNA_APP_ID and ADZUNA_APP_KEY in backend/.env,
plus GROQ_API_KEY or OPENAI_API_KEY. Restart the backend after changes.
Auto mode prefers Groq (openai/gpt-oss-20b). Set LLM_PROVIDER to groq or
openai to pin the provider. No requests automatically switch to a second
billing account. The status endpoint shows the selected provider without
returning secrets. Requests count against provider quotas and may incur charges.
Keep this prototype local. Run a single API worker. See persistence details below.

LangGraph routes intake to clarification or search. Clarification interrupts,
then resumes with a full revised request on the original thread. Live searches
expand the time window twice if fewer than 30 unique postings are found.
The report node produces a validated brief and Markdown export.

Test with `cd backend && .venv/bin/python -m pytest`. Check the frontend with
`cd frontend && npm run build`.

## Market analysis

LangGraph sends batches of up to 20 postings to skill extraction workers.
Each worker reads titles and the first
3,000 description characters. Live mode requests verbatim skills, checks them
against source text and falls back to keyword matching after two failed attempts.
A mention need not be a hiring requirement. Expand skills to inspect source IDs.
Support labels use fewer than 15, 15–49 and 50+ observations to flag small samples.
These heuristic labels do not measure statistical significance or representativeness.

Each run permits three concurrent tasks. A shared semaphore caps extraction
at four concurrent calls across the process. Groq extraction uses one slot
to reduce bursts on the free tier. Its client retries temporary failures
twice. A second run may take longer if the token quota is busy. An additive state reducer collects
batch results. The analysis node rejects duplicate or missing source IDs, then
computes statistics once in original posting order. Approved searches stream
batch completions when multiple batches are present. The 201-posting test
uses controlled data to verify three workers overlap. A separate simulated
Adzuna test verifies 250 postings fan out to 13 batches.

### Search options

Expand **Search options** under the search box. Both options default to off.

- **Deep search** (Adzuna only) requests up to five pages of 50 in round one.
  A short page ends pagination. Each of the two possible broader rounds uses
  one page. Budget up to seven listing calls before transport retries, plus
  model calls for extraction. Availability and deduplication affect actual counts.
  A later page failure keeps prior pages and flags partial coverage.
- **Save and reuse approved plans** requires plan review. Approve an edited
  plan, start a new search with the same request and enable memory again.
  Scout preloads the saved plan for fresh approval. After clarification use
  the revised request. Matching ignores case and surrounding whitespace.
  LangGraph SqliteStore saves approved plans in backend/scout.sqlite3.plans.sqlite3
  by browser profile, mode and request hash. A random localStorage identifier
  selects the profile. Disabling memory skips lookup and saving. Existing
  entries persist without expiry. Browser identifiers provide no authentication.
  Keep this feature local until accounts and deletion controls are available.

Pay uses non-predicted, positive local amounts with known country currency.
Adzuna bounds are treated as annual. Only explicitly marked hourly records
are scaled by 2,080, and the current API adapter supplies no period override.
Use the midpoint or the single available bound. Inclusive quartiles require
four usable postings. Usable pay coverage may understate disclosure.

## Brief and downloads

JSON and Markdown use the same Pydantic brief. In live mode the model selects
a finding and skills by index. Templates keep numbers tied to the data.
The title comes from the search plan. The suggested annual band uses the middle
half only with at least 15 usable pay observations and 25% coverage to reduce
sensitivity to a few outliers. These are prototype thresholds.

Preview, partial and under-30 samples cap confidence at Low. For these runs
or less than half dated, Competitive is a required-category placeholder and
cannot support a hiring decision. Otherwise 25+ employers and 30+ postings
in seven days trigger Hard to fill. Fewer than 10 employers and fewer than
five recent postings trigger Favourable. Remaining runs are Competitive.
These uncalibrated demand proxies are sensitive to API sampling and search scope.
Downloads include the original request, clarification answers and source URLs.

See the [one-page design write-up](docs/writeup.md) for trade-offs and limitations.

## System design

Scout is a modular monolith. Each request can finish or pause in a single
API call. This keeps deployment small and makes graph routing easy to inspect.

```mermaid
flowchart TD
  UI[React · tab session] --> API[FastAPI · main.py]
  API --> R[Run ownership and capacity · runs.py]
  R --> G[LangGraph · workflow.py]
  G <--> DB[(SQLite checkpoints)]
  G --> I[Intake]
  I -->|Ambiguous| Q[Interrupt for clarification]
  Q -->|Revised request| I
  I -->|Review enabled| P1[Interrupt for plan approval]
  P1 -->|Approved or edited| F[Search and deduplicate]
  I -->|Clear and review off| F
  F <--> P[Jobs API · providers.py]
  F -->|Thin live sample · up to two expansions| F
  F -->|Send one task per batch| E[Extract skills in parallel]
  E --> A[Validate source IDs and aggregate statistics]
  F -->|No matches| A
  A --> B[Validated brief · brief.py]
  B --> API
```

- POST /api/research creates a random thread. GET /api/research/{id}
  returns its latest paused or completed state. The browser stores the ID in
  sessionStorage. Refresh after upgrading the client and start a new run for
  any session created before SQLite was introduced.
- POST /api/research/{id}/resume takes request and revision from the paused
  interaction. A single owner checks the revision and executes the graph.
  Concurrent or stale answers return 409. Independent runs share four slots.
  Up to eight additional requests can wait for five seconds. Overload returns
  503 for JSON requests or an error event during streaming. The lock protects admission only, so network calls
  from unrelated threads can overlap.
- A transient provider error allows two additional transport attempts with
  backoff. Long Retry-After values stop retries. Search expansion separately
  changes the query. A failed fetch keeps earlier results and adds a warning.
- SQLite saves requests, answers, posting data and reports in backend/scout.sqlite3.
  The final snapshot replaces intermediate checkpoints on completion.
  Browser local storage keeps up to 30 completed report links with titles,
  locations, counts and outlooks. New search clears the tab pointer only. Data persists until manually removed.
  To reset local history, stop the server and remove that database and its
  matching WAL and SHM files. Clear site data to forget local links. Do not share checkpoint files or run IDs.
- A crash during an in-flight call can require a fresh search. Requests are
  synchronous and unauthenticated. Before public hosting, enforce user ownership,
  retention limits and per-user quotas. For multiple workers, move checkpoints
  and run ownership to a shared database with atomic revision checks and use
  a durable worker queue for long jobs.

## Review and live progress

React enables plan review by default. Uncheck review for the direct path.
API clients opt in with `{"request":"Engineer, Berlin","review":true}`.
After clarification the same thread pauses again with `awaiting_approval`.
Review the role and location. Adzuna also permits country and alternate titles.
The initial approved search uses the main title. Subsequent Adzuna rounds
may use only approved variants or the original title.

POST /api/research/{id}/approve accepts revision, role, location, country
and variants. Preview uses an empty country and no variants. The default
response is JSON. React requests text/event-stream via fetch and receives
progress events from completed graph nodes followed by result or error.
Direct searches without approval still use a single JSON response.
A disconnected client can retrieve the completed run via GET after processing
finishes. The stream has no replay buffer. Refresh during processing can
return a busy response. Never resend an approval to poll for a result.

## Brief library

Open a sample card to inspect a recorded report without calling either provider.
The sample data in frontend/public/examples includes the matching market metrics
and public posting references. Use the Sources view to search and page through
postings. Select a skill, an employer or a finding to see its supporting sources.
Only the two published examples are bundled. New searches stay local.

## Recorded live searches

Both examples used Groq GPT-OSS 20B and Adzuna. Source numbers refer to
the ordered links in each brief. Tracking query strings have been removed.

- [Data Analyst in Bangalore](samples/clear_request/brief.md) ran directly.
- [Engineer in Texas](samples/ambiguous_request/brief.md) paused and resumed
  with Senior Software Engineer in Austin. One batch used keyword fallback.
  The API search targeted the broader title, so full-stack work is not guaranteed.

Each folder includes the JSON export. The samples cover one page per search
and salaries were usable for only five postings in each. They illustrate the
workflow and should not be treated as citywide benchmarks.

## Hosted assessment preview

The Render Blueprint uses one Docker service and a Free Postgres quota ledger.
The database expires after 30 days. Live research fails closed if counters
are unavailable. Keep the original database for the entire trial. Replacing it
resets the deployment counters. Only provider names, times and token counts
are stored there. Runs and plan memory are temporary on the free web service.

Anonymous visitors get Arbeitnow keyword searches and the recorded examples.
To enable protected access configure GROQ_API_KEY, ADZUNA_APP_ID, ADZUNA_APP_KEY,
LLM_PROVIDER=groq and a high-entropy SCOUT_ACCESS_CODE (at least 24 characters)
as Render secrets. Never include credentials in the frontend. Enter the code
under Live access for each new page session. Keep it private. Re-enter it
after refresh before resuming. Use HTTPS only.

Hosted live searches require plan approval. One page per run, no automatic
expansion or transport retries. Adzuna limits are 1/minute, 2/rolling day
and 8 total for this database. Local usage and other clients are separate.
Groq GPT-OSS 20B is limited to 8 requests/minute and 80/rolling day.
Reserve prompt bytes plus 1,280 for framing and generation, then reconcile
to reported tokens under budgets of 7,400/minute and 100,000/day.
Skill prompts include the first 125 characters per posting. Keyword fallback
uses the longer original text. Model output is capped at 1,024 tokens.
Free tier provider limits remain authoritative. See [rollout notes](docs/scalability.md).
