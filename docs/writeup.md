# Scout · Turning a hiring request into a market brief

### Architecture and evidence

React collects the request and presents the evidence. FastAPI assigns a thread ID and hands execution to a LangGraph state graph. Its typed state keeps the original request, revisions, approved search, postings, extraction results and final brief together. That lets the report explain how the search changed.

Two conditional routes drive research. Intake checks whether the role and location are clear. After each live search, the graph checks whether it has 30 unique postings. It can expand the date window twice, from 30 to 45 to 60 days, before reporting a small sample.

Optional deep search reads up to five initial pages. A later page failure preserves earlier results with a warning. LangGraph’s `Send` distributes groups of up to 20 postings across three workers per run. Each posting keeps its original source number. A reducer collects the results, and the next node checks that every source appears exactly once. Python calculates the median and quartiles from individual salaries. This avoids giving a short final batch the same weight as a full batch.

In live mode the model chooses a search title, extracts skills and selects findings by index. Python checks skill mentions against the source text and supplies the numbers. JSON and Markdown share one validated Pydantic brief.

### Human review

“Engineer, Berlin” triggers a clarification before any job search. LangGraph saves the thread in SQLite at `interrupt()`. The revised request returns via `Command(resume=...)`. The optional second pause lets the user edit the plan. Each answer must match the current checkpoint revision. Opt-in LangGraph Store memory recalls approved edits for matching requests in the same browser profile. Reuse always requires fresh approval.

### Where the brief can mislead

A posting measures employer demand. It cannot establish candidate availability or time to hire. A provisional “Competitive” label means the sample is too weak to classify. Confidence labels reflect counts and cannot correct sampling bias.

A technology in a company description may be irrelevant to the role. Truncated text can also hide requirements. When both extraction attempts fail, a keyword fallback preserves coverage and records the limitation. A salary recommendation requires at least 15 usable observations and 25% coverage. Employers that publish pay may still differ from those that omit it.

### Next steps

Validate live results against manually reviewed postings, measure skill precision, and calibrate the outlook against actual hiring outcomes. Before shared deployment, add user ownership, checkpoint expiry and durable background execution.
