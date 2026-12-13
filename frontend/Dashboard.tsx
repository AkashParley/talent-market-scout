import { useState } from "react";
import type { Result } from "./main";
import { examples } from "./Library";
import { download } from "./report";
import {
  ArrowLeft,
  ArrowRight,
  ArrowUpRight,
  Plus,
  MapPin,
  Download,
  BriefcaseBusiness,
  CalendarDays,
  Building2,
  Wallet,
  ChevronDown,
  Search,
} from "lucide-react";
type Filter = { title: string; ids: number[] };

export function Dashboard({
  result,
  back,
  start,
}: {
  result: Result;
  back: () => void;
  start: () => void;
}) {
  const { brief: b, markdown, market: m, jobs, plan } = result;
  const [section, setSection] = useState("Overview");
  const [filter, setFilter] = useState<Filter>();
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(0);
  const [all, setAll] = useState(false);
  if (!b || !m) return null;
  const { hiring_outlook: o, run_notes: notes, recommendations: a } = b;
  const pay = (n: number) =>
    new Intl.NumberFormat("en-US", {
      currency: m!.currency || "USD",
      style: "currency",
      maximumFractionDigits: 0,
    }).format(n);
  const salaries = Object.keys(m.salaries).length;
  const metrics = [
    {
      label: "Job postings",
      value: jobs.length,
      sub: "After deduplication",
      Icon: BriefcaseBusiness,
    },
    {
      label: "Employers",
      value: m.employers.length,
      sub: "Distinct company names",
      Icon: Building2,
    },
    {
      label: "Last 7 days",
      value: m.dated ? m.recent.length : "—",
      sub: "Of " + m.dated + " dated listings",
      Icon: CalendarDays,
    },
    {
      label: "Median annual pay",
      value: m.median_pay ? pay(m.median_pay) : "Unavailable",
      sub: salaries + " of " + jobs.length + " with usable pay",
      Icon: Wallet,
    },
  ];
  const selectedIds = filter && new Set(filter.ids);
  const matches = jobs
    .map((job, i) => ({ ...job, id: i + 1 }))
    .filter(
      (j) =>
        (!selectedIds || selectedIds.has(j.id)) &&
        [j.title, j.company, j.location]
          .join(" ")
          .toLowerCase()
          .includes(search.toLowerCase().trim()),
    );
  const size = 10;
  function turn(index: number) {
    setPage(index);
    document.querySelector(".subnav")?.scrollIntoView({ block: "start" });
  }
  function show(name: string, next?: Filter) {
    setSection(name);
    setFilter(next);
    setPage(0);
    setSearch("");
    requestAnimationFrame(() =>
      document.querySelector(".subnav")?.scrollIntoView({ block: "nearest" }),
    );
  }
  function sources(title: string, ids: number[]) {
    show("Sources", { title, ids });
    requestAnimationFrame(() =>
      document.querySelector(".subnav")?.scrollIntoView({ block: "start" }),
    );
  }
  return (
    <div className="dashboard">
      <div className="row tools">
        <button onClick={back}>
          <ArrowLeft /> Brief library
        </button>
        <button onClick={start}>
          <Plus />
          New search
        </button>
      </div>
      <div className="row report-head">
        <div>
          <div className="eyebrow">
            <span />
            {examples.some((x) => x.id === result.id)
              ? "Sample brief · Adzuna"
              : "Talent market brief"}
          </div>
          <h1>{plan.role}</h1>
          <div className="meta">
            <MapPin />
            {plan.location}
          </div>
        </div>
        <div className="downloads">
          <button
            onClick={() =>
              download(JSON.stringify(b, null, 2), "json", "application/json")
            }
          >
            <Download />
            JSON
          </button>
          <button
            className="primary"
            onClick={() => download(markdown, "md", "text/markdown")}
          >
            <Download />
            Markdown
          </button>
        </div>
      </div>
      {(result.warning || jobs.length < 30) && (
        <p role="alert">
          {result.warning ||
            "Small sample. Try a broader job title before drawing conclusions."}
        </p>
      )}
      <div className="metrics">
        {metrics.map(({ Icon, label, value, sub }) => (
          <div key={label}>
            <span className="meta">
              <Icon />
              {label}
            </span>
            <b>{value}</b>
            {sub}
          </div>
        ))}
      </div>
      <div className="subnav">
        {["Overview", "Insights", "Sources", "Run notes"].map((name) => (
          <button
            key={name}
            aria-pressed={name === section}
            onClick={() => show(name)}
          >
            {name}
            {name === "Sources" && <small>{jobs.length}</small>}
          </button>
        ))}
      </div>
      {section === "Overview" && (
        <div className="columns">
          <div>
            <article>
              <h2>Hiring outlook</h2>
              <strong className="outlook">
                {o.reason.startsWith("Provisional")
                  ? "Insufficient evidence"
                  : o.category}
              </strong>
              <p>{o.reason}</p>
              <p>{b.summary}</p>
            </article>
            <article>
              <h2>Recommendations</h2>
              <h4>Suggested title</h4>
              {a.suggested_title}
              <h4>Salary band</h4>
              {a.salary_band}
              {m.middle_half.length > 0 && (
                <p>
                  Observed middle 50% · {m.middle_half.map(pay).join(" – ")}
                </p>
              )}
              <h4>Priority skills</h4>
              <div className="tags">
                {a.priority_skills.length
                  ? a.priority_skills.map((s) => <span key={s}>{s}</span>)
                  : "Insufficient evidence"}
              </div>
            </article>
          </div>
          <div>
            <article>
              <h2>Skill mentions</h2>
              <p>Select a skill to see its source postings.</p>
              {m.skills.slice(0, all ? undefined : 6).map((s) => (
                <button
                  className="skill"
                  key={s.name}
                  onClick={() => sources(s.name, s.postings)}
                >
                  <span className="row">
                    {s.name}
                    <span>
                      {s.postings.length} of {jobs.length} · {s.confidence}{" "}
                      confidence
                    </span>
                  </span>
                  <span className="track">
                    <span
                      style={{
                        width: (s.postings.length / jobs.length) * 100 + "%",
                      }}
                    />
                  </span>
                </button>
              ))}
              {!m.skills.length && (
                <p>No skills detected in the available descriptions.</p>
              )}
              {m.skills.length > 6 && (
                <button className="more" onClick={() => setAll(!all)}>
                  {all
                    ? "Show fewer"
                    : "See all " + m.skills.length + " skills"}
                  <ChevronDown />
                </button>
              )}
            </article>
            <article>
              <h2>Top employers</h2>
              {m.employers.slice(0, 6).map((e) => (
                <button
                  className="row employer"
                  key={e.name}
                  onClick={() => sources(e.name, e.postings)}
                >
                  {e.name}
                  <span>
                    {e.postings.length}
                    <ArrowRight />
                  </span>
                </button>
              ))}
            </article>
          </div>
        </div>
      )}
      {section === "Insights" && (
        <article>
          <h2>Evidence and confidence</h2>
          {!b.insights.length && <p>No supported findings available.</p>}
          {b.insights.map((i, k) => (
            <div className="finding" key={k}>
              <strong>{i.confidence} confidence</strong>
              <p>{i.finding}</p>
              <button
                onClick={() => sources("Insight " + (k + 1), i.source_ids)}
              >
                View supporting postings ({i.supporting_postings}){" "}
                <ArrowRight />
              </button>
            </div>
          ))}
        </article>
      )}
      {section === "Sources" && (
        <article>
          <div className="row source-head">
            <h2>Source postings ({matches.length})</h2>
            <label className="filter">
              <Search />
              <input
                aria-label="Filter source postings"
                placeholder="Search titles and employers"
                value={search}
                onChange={(e) => {
                  setSearch(e.target.value);
                  setPage(0);
                }}
              />
            </label>
          </div>
          {filter && (
            <button className="more" onClick={() => show("Sources")}>
              {filter.title} · Clear filter
            </button>
          )}
          {!matches.length && <p>No matching postings.</p>}
          {matches.slice(page * size, (page + 1) * size).map((j) => (
            <a
              key={j.id}
              className="posting"
              target="_blank"
              rel="noreferrer"
              href={j.url}
            >
              <small>#{j.id}</small>
              <div>
                {j.title}
                <span className="meta">
                  {j.company} · {j.location}
                </span>
              </div>
              <ArrowUpRight />
            </a>
          ))}
          {matches.length > size && (
            <div className="row pager">
              <button disabled={!page} onClick={() => turn(page - 1)}>
                <ArrowLeft />
                Previous
              </button>
              Page {page + 1} of {Math.ceil(matches.length / size)}
              <button
                disabled={(page + 1) * size >= matches.length}
                onClick={() => turn(page + 1)}
              >
                Next
                <ArrowRight />
              </button>
            </div>
          )}
        </article>
      )}
      {section === "Run notes" && (
        <article>
          <h2>Research record</h2>
          <p>
            {notes.original_request} · {notes.search_rounds} completed rounds
          </p>
          {notes.clarifications.map((c, i) => (
            <div key={i}>
              <h4>{c.questions.join(" ")}</h4>
              <p>{c.answer}</p>
            </div>
          ))}
          <h2>Method and assumptions</h2>
          {notes.assumptions.map((x) => (
            <p key={x}>{x}</p>
          ))}
        </article>
      )}
    </div>
  );
}
