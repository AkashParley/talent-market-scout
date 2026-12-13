# How much traffic can Scout handle?

**Use one API worker for the local demo.** Four graph executions can work at
once. Eight additional requests can wait up to five seconds. A busy server
rejects excess work so that new requests cannot consume unlimited model quota.
The limit is per process. The queue is in memory and has no durability or FIFO
guarantee. The trial jobs API and Groq's token quota will often limit throughput
before the Mac does.

## Local benchmark

Measured on an Apple M2 with 8 GB RAM. In-process FastAPI TestClient requests
exercise routing, LangGraph, extraction, aggregation, validation, JSON and
Markdown, and SQLite. The jobs fixture sleeps 120 ms and supplies synthetic
postings. This workload uses preview keyword extraction. The second experiment
below simulates the model path. Neither measures real vendor or internet latency.

| Postings per run | Simultaneous clients | Completed / submitted | Median | p95 | Completions/s |
|---|---:|---:|---:|---:|---:|
| 50 | 1 | 6/6 | 166 ms | 169 ms | 6.0 |
| 50 | 4 | 24/24 | 220 ms | 233 ms | 17.9 |
| 50 | 12 | 72/72 | 444 ms | 665 ms | 18.1 |
| 201 | 4 | 12/12 | 427 ms | 435 ms | 9.2 |
| 50, overload test | 24 | 24/48 | 441 ms | 654 ms | 18.3 |

The overload test uses a separate in-memory database. The 24 excess requests
received 503. Latencies are for successes only. These short bursts establish
a local baseline. They do not establish sustained capacity or a production SLA.

Before queuing, the 12-client workload completed 24/72 and returned 48 busy
responses. Its successful p95 was 250 ms. Waiting improves completion at the cost
of higher tail latency. The 201-posting clarification, approval, event stream and
restore check took 224 ms and emitted 15 events. TestClient buffers streams,
so this measures the entire flow rather than time to first event.

### Storage

The file-backed workload ended at 8.84 MiB for 115 finished runs. The original
ended at 25.84 MiB for 67 finished runs because more requests were rejected.
These totals describe different run counts. SQLite stores the last full snapshot
of each newly completed run. Earlier intermediate checkpoints for that run are
discarded. Paused threads retain the history needed to resume. Database growth
continues as searches accumulate. Compaction depends on the pinned SQLite saver
schema and must be rechecked on upgrades.

### Simulated provider path

A separate 12-client test runs the live graph with a fake structured model,
the LangChain job tool, and synthetic Adzuna responses. Delays are 50 ms per
intake, tool selection or editorial choice, 100 ms per extraction, and 120 ms
per listing request. Extraction uses the single Groq slot. All 24 responses
across the two scenarios passed checks on role, posting count, pay and skills.

| Simultaneous requests | Listing calls | Extraction calls | Longest request |
|---|---:|---:|---:|
| 12 different titles | 12 | 36 | 4.09 s |
| 12 identical titles | 1 | 3 | 1.00 s |

The original two-second wait rejected three of the distinct requests. The
five-second limit covered this test. Longer real provider waits can still cause
rejections. Identical titles still incurred 12 calls each for intake, tool
selection and editorial choice. The cache shares only public job searches and
matching document batches. It keeps 32 listing entries and 64 extraction
entries for up to 15 minutes per process. Empty listing results, failed calls
and fallback skill results are not retained. Restarting clears both caches.

## Reproduction

From backend with the project virtual environment installed, run

```sh
.venv/bin/python -m pytest -q
.venv/bin/python benchmark.py
.venv/bin/python provider_benchmark.py
```

Browser checks in Chrome covered 320, 390, 768 and 1366 pixel widths with
the two recorded reports. The 390 and 1366 pixel runs also used an isolated
backend with 201 fixtures to verify clarification, editing, approval, streaming,
pagination, reload and library recovery.

## Before wider deployment

1. Add user authentication and run ownership. Run IDs currently act as bearer
   links. Set retention policies for local summaries, reports and abandoned runs.
2. Budget requests and tokens by provider and user. A single extraction slot
   limits concurrency but cannot guarantee compliance with token quotas.
3. Move long searches to a durable worker queue, add cancellation and idempotent
   starts, and isolate recovery traffic. Use shared database leases for atomic
   resume and shared checkpoints before adding more API workers.
4. Run a sustained staging test with representative provider latencies, faults
   and quotas. Track time to first event, p95 completion time, busy responses,
   provider throttling, cache hits, storage growth and cost per successful brief.
