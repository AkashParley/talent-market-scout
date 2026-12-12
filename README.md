# Scout

Local prototype for talent research. Requires Node 20.20+ and Python 3.14 with uv.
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

With all three credentials in backend/.env, restart the backend to enable the
experimental OpenAI and Adzuna integration. Requests can incur provider charges.
Keep this prototype local. Threads live in memory and expire on restart.

LangGraph routes intake to clarification or search. Clarification interrupts,
then resumes with a full revised request on the original thread. Live searches
expand the time window twice if fewer than 30 unique postings are found.
Batch analysis, evidence validation and report generation are pending.

Test with `cd backend && .venv/bin/python -m pytest`. Check the frontend with
`cd frontend && npm run build`.
