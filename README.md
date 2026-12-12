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
The report node produces a validated brief and Markdown export.

Test with `cd backend && .venv/bin/python -m pytest`. Check the frontend with
`cd frontend && npm run build`.

## Market analysis

The analysis node processes 20 postings at a time using titles and the first
3,000 description characters. Live mode requests verbatim skills, checks them
against source text and falls back to keyword matching after two failed attempts.
A mention need not be a hiring requirement. Expand skills to inspect source IDs.
Support labels use fewer than 15, 15–49 and 50+ observations to flag small samples.
These heuristic labels do not measure statistical significance or representativeness.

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
