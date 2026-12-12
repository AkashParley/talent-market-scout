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
  plan: { questions: string[]; role: string; location: string };
  warning?: string;
  jobs: { title: string; company: string; location: string; url: string }[];
};
function App() {
  const [source, setSource] = useState("");
  const [query, setQuery] = useState("");
  const [result, setResult] = useState<Result>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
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
      .then((d) => setSource(d.source))
      .catch(() => setError("Backend unavailable. Refresh to retry."));
  }, []);
  async function submit() {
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
            setQuery("");
            setError("");
          }}
        >
          <Plus size={16} />
          New search
        </button>
      </header>
      <main>
        <small>
          {source === "Arbeitnow"
            ? "Arbeitnow · Limited preview"
            : source || "Connecting…"}
        </small>
        <h1>
          {paused
            ? "Refine your search"
            : result
              ? "Market research"
              : "Who are you hiring?"}
        </h1>
        {paused ? (
          <>
            {result.plan.questions.map((q) => (
              <p key={q}>{q}</p>
            ))}
            <p>Update the full request below with your answer.</p>
          </>
        ) : (
          <p>Enter a job title and location to explore recent postings.</p>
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
            placeholder="Software Engineer, Berlin"
          />
          <button disabled={busy || query.trim().length < 2}>
            {busy ? "Searching…" : paused ? "Continue" : "Search"}
            <ArrowRight size={17} />
          </button>
        </form>
        {error && <p role="alert">{error}</p>}
        {!result && (
          <section>
            {(source === "Adzuna"
              ? ["Data Analyst, Bangalore", "Engineer, Texas"]
              : [
                  "Software Engineer, Berlin",
                  "Developer, Berlin",
                  "Product Engineer, Berlin",
                ]
            ).map((x) => (
              <button key={x} disabled={busy} onClick={() => setQuery(x)}>
                {x}
              </button>
            ))}
          </section>
        )}
        {result && !paused && (
          <>
            <h3>
              {result.jobs.length} matches · {result.plan.role} in{" "}
              {result.plan.location}
            </h3>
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
            <BriefPanel brief={result.brief} markdown={result.markdown} />
            {result.market && result.jobs.length > 0 && (
              <MarketPanel
                key={result.id}
                data={result.market}
                total={result.jobs.length}
              />
            )}
            {result.jobs.map((j, i) => (
              <a
                id={"job-" + (i + 1)}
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
