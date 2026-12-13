import { Terrain } from "./Terrain";
import {
  CodeXml,
  ChartNoAxesColumn,
  Layers,
  ArrowUpRight as Open,
} from "lucide-react";
import { Review, readEvents, type Plan } from "./Review";
import { BriefPanel, type ReportFields } from "./BriefPanel";
import { MarketPanel, type Market } from "./MarketPanel";
import { useState, useEffect } from "react";
import { createRoot } from "react-dom/client";
import {
  Radar,
  ArrowRight,
  ArrowUpRight,
  Plus,
  Search,
  MapPin,
} from "lucide-react";
import "@fontsource-variable/inter";
import "./style.css";

type Result = ReportFields & {
  market: Market | null;
  id: string;
  revision: string;
  request: string;
  plan: Plan;
  awaiting_approval: boolean;
  warning?: string;
  jobs: { title: string; company: string; location: string; url: string }[];
};
function App() {
  const [provider, setProvider] = useState("");
  const [source, setSource] = useState("");
  const [query, setQuery] = useState("");
  const [result, setResult] = useState<Result>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [review, setReview] = useState(true);
  const [steps, setSteps] = useState<string[]>([]);
  const reviewing = result?.awaiting_approval;
  async function approve(plan: Plan) {
    if (!result || busy) return;
    setBusy(true);
    setError("");
    setSteps([]);
    try {
      const response = await fetch("/api/research/" + result.id + "/approve", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Accept: "text/event-stream",
        },
        body: JSON.stringify({ ...plan, revision: result.revision }),
      });
      const completed = await readEvents(response, (msg) =>
        setSteps((old) => [...old, msg]),
      );
      setResult(completed);
      setQuery(completed.plan.role + ", " + completed.plan.location);
      setSteps((old) => [...old, "Brief ready"]);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Connection failed");
    } finally {
      setBusy(false);
    }
  }
  const complete = !!result?.brief;
  const paused = !!result?.plan.questions.length;
  useEffect(() => {
    const key = sessionStorage.getItem("scout.run");
    if (key) {
      setBusy(true);
      fetch("/api/research/" + encodeURIComponent(key))
        .then(async (r) => {
          const data = await r.json();
          if (!r.ok)
            throw Error(data.detail || "Could not recover this search.");
          setResult(data);
          setQuery(data.request);
        })
        .catch((e) => setError(e.message))
        .finally(() => setBusy(false));
    }
    fetch("/api/status")
      .then((r) => r.json())
      .then((d) => {
        setSource(d.source);
        setProvider(
          d.provider === "groq"
            ? "Groq"
            : d.provider === "openai"
              ? "OpenAI"
              : "",
        );
      })
      .catch(() => setError("Backend unavailable. Refresh to retry."));
  }, []);
  async function submit() {
    setSteps([]);
    setBusy(true);
    setError("");
    try {
      const r = await fetch(
        "/api/research" + (paused ? "/" + result!.id + "/resume" : ""),
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            request: query.trim(),
            review: paused ? undefined : review,
            revision: paused ? result?.revision : undefined,
          }),
        },
      );
      const d = await r.json();
      if (!r.ok)
        throw Error(
          typeof d.detail === "string"
            ? d.detail
            : "Check your request and retry.",
        );
      setResult(d);
      sessionStorage.setItem("scout.run", d.id);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Connection failed");
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <header>
        <strong>
          <Radar size={29} /> Scout
        </strong>
        <span>Talent intelligence</span>
        <button
          disabled={busy}
          onClick={() => {
            sessionStorage.removeItem("scout.run");
            setResult(undefined);
            setSteps([]);
            setQuery("");
            setError("");
          }}
        >
          <Plus size={16} />
          New search
        </button>
      </header>
      <main className={complete ? "dashboard" : ""}>
        <div className="hero">
          {!complete && <Terrain />}
          <div className="intro">
            <small>
              {source === "Arbeitnow"
                ? "Arbeitnow · Limited preview"
                : [source, provider].filter(Boolean).join(" · ") ||
                  "Connecting…"}
            </small>
            <h1>
              {reviewing
                ? "Review search plan"
                : paused
                  ? "Refine your search"
                  : result
                    ? result.plan.role + " · " + result.plan.location
                    : "Who are you hiring?"}
            </h1>
            {!complete &&
              (reviewing && result ? (
                <Review
                  key={result.revision}
                  live={source === "Adzuna" || !!result.plan.country}
                  plan={result.plan}
                  busy={busy}
                  approve={approve}
                />
              ) : (
                <>
                  {paused ? (
                    <>
                      {result.plan.questions.map((q) => (
                        <p key={q}>{q}</p>
                      ))}
                      <p>Update the full request below with your answer.</p>
                    </>
                  ) : (
                    <p>
                      Compare hiring demand, pay and skills from real job
                      postings.
                    </p>
                  )}
                  <form
                    onSubmit={(e) => {
                      e.preventDefault();
                      submit();
                    }}
                  >
                    <Search size={22} />
                    <input
                      aria-label="Hiring request"
                      value={query}
                      disabled={busy}
                      maxLength={600}
                      onChange={(e) => setQuery(e.target.value)}
                      placeholder="Enter a role and location"
                    />
                    <button disabled={busy || query.trim().length < 2}>
                      {busy ? "Searching…" : paused ? "Continue" : "Search"}
                      <ArrowRight size={17} />
                    </button>
                  </form>
                  {!paused && (
                    <label className="opt">
                      <input
                        type="checkbox"
                        checked={review}
                        disabled={busy}
                        onChange={(e) => setReview(e.target.checked)}
                      />{" "}
                      Review the plan before searching
                    </label>
                  )}
                </>
              ))}
            {complete && (
              <p>
                Talent market brief · {result?.jobs.length} matching postings
              </p>
            )}
          </div>
        </div>
        {steps.length > 0 && !complete && (
          <ol className="events" aria-live="polite">
            {steps.map((msg, i) => (
              <li key={i}>{msg}</li>
            ))}
          </ol>
        )}
        {error && <p role="alert">{error}</p>}
        {!result && (
          <>
            <h2>Try an example</h2>
            <section className="examples">
              {(source === "Adzuna"
                ? [
                    "Data Analyst, Bangalore",
                    "Engineer, Texas",
                    "Product Manager, London",
                  ]
                : [
                    "Software Engineer, Berlin",
                    "Developer, Berlin",
                    "Product Engineer, Berlin",
                  ]
              ).map((x, i) => {
                const Icon = [CodeXml, ChartNoAxesColumn, Layers][i];
                return (
                  <button
                    key={x}
                    disabled={busy}
                    onClick={() => {
                      setQuery(x);
                      document
                        .querySelector<HTMLInputElement>(
                          'input[aria-label="Hiring request"]',
                        )
                        ?.focus();
                    }}
                  >
                    <Icon />
                    <div>
                      {x.split(",")[0]}
                      <aside>
                        <MapPin size={13} />
                        {x.split(",")[1]}
                      </aside>
                    </div>
                    <Open size={17} />
                  </button>
                );
              })}
            </section>
          </>
        )}
        {result && complete && (
          <>
            {result.warning ? (
              <p role="alert">{result.warning}</p>
            ) : (
              result.jobs.length < 30 && (
                <p>
                  Limited evidence. Try a broader title before drawing
                  conclusions.
                </p>
              )
            )}
            <div className="columns">
              <BriefPanel brief={result.brief} markdown={result.markdown} />
              {result.market && result.jobs.length > 0 && (
                <MarketPanel
                  key={result.id}
                  data={result.market}
                  total={result.jobs.length}
                />
              )}
            </div>
            {result.jobs.length > 0 && <h2>Source postings</h2>}
            {result.jobs.map((j, i) => (
              <a
                id={"job-" + (i + 1)}
                className="posting"
                key={j.url}
                href={j.url}
                target="_blank"
                rel="noreferrer"
              >
                <div>
                  #{i + 1} · {j.title}
                  <aside>
                    {j.company} · {j.location}
                  </aside>
                </div>
                <ArrowUpRight size={18} />
              </a>
            ))}
          </>
        )}
        {source === "Arbeitnow" && (
          <footer>
            <MapPin size={17} />
            Preview searches one page of mostly German listings by exact phrase.
            AI analysis is off.
          </footer>
        )}
      </main>
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
