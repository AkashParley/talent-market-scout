import { Terrain } from "./Terrain";
import { Library, remember as rememberBrief, examples } from "./Library";
import { Dashboard } from "./Dashboard";
import {
  Compass,
  ArrowRight,
  CircleHelp,
  X,
  Search,
  FolderOpen,
  LoaderCircle,
} from "lucide-react";
import "@fontsource-variable/newsreader";
import "@fontsource-variable/newsreader/wght-italic.css";
import { Review, readEvents, type Plan } from "./Review";
import type { ReportFields, Market } from "./report";

import { useState, useEffect } from "react";
import { createRoot } from "react-dom/client";
import "@fontsource-variable/inter";
import "./style.css";

export type Result = ReportFields & {
  market: Market | null;
  id: string;
  revision: string;
  request: string;
  plan: Plan;
  awaiting_approval: boolean;
  remembered?: boolean;
  warning?: string;
  jobs: { title: string; company: string; location: string; url: string }[];
};
function App() {
  const [code,setCode]=useState("");
  const access = (): Record<string,string> => code ? {"X-Scout-Code":code} : {};
  const [temporary, setTemporary] = useState(false);
  const [provider, setProvider] = useState("");
  const [source, setSource] = useState("");
  const [query, setQuery] = useState("");
  const [result, setResult] = useState<Result>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [deep, setDeep] = useState(false);
  const [remember, setRemember] = useState(false);
  const [review, setReview] = useState(true);
  const [steps, setSteps] = useState<string[]>([]);
  const [library, setLibrary] = useState(false);
  function reset(toLibrary = false) {
    sessionStorage.removeItem("scout.run");
    setResult(undefined);
    setQuery("");
    setError("");
    setSteps([]);
    setLibrary(toLibrary);
    window.scrollTo(0, 0);
  }
  async function open(id: string) {
    const sample = examples.some((r) => r.id === id);
    setBusy(true);
    setError("");
    try {
      const r = await fetch(
        sample
          ? "/examples/" + id + ".json"
          : "/api/research/" + encodeURIComponent(id),
      );
      if (!r.ok)
        throw Error(
          r.status === 409
            ? "This search is still processing. Refresh shortly."
            : "Could not recover this search.",
        );
      const data = await r.json();
      setResult(data);
      setQuery(data.request);
      setLibrary(false);
      sessionStorage.setItem("scout.run", id);
      window.scrollTo(0, 0);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Unable to open the brief.");
    } finally {
      setBusy(false);
    }
  }
  useEffect(() => {
    if (result?.brief) rememberBrief(result);
  }, [result]);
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
          ...access(),
          Accept: "text/event-stream",
        },
        body: JSON.stringify({ ...plan, revision: result.revision }),
      });
      const completed = await readEvents(response, (msg) =>
        setSteps((old) => [...old, msg]),
      );
      window.scrollTo(0, 0);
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
    if (key) void open(key);
    fetch("/api/status")
      .then((r) => r.json())
      .then((d) => {
        setTemporary(!!d.temporary);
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
    if (busy || query.trim().length < 2) return;
    setSteps([]);
    setBusy(true);
    setError("");
    try {
      let profile;
      if (!paused && remember && review) {
        profile = localStorage.getItem("scout.profile") || crypto.randomUUID();
        localStorage.setItem("scout.profile", profile);
      }
      const r = await fetch(
        "/api/research" + (paused ? "/" + result!.id + "/resume" : ""),
        {
          method: "POST",
          headers: { ...access(), "Content-Type": "application/json" },
          body: JSON.stringify({
            request: query.trim(),
            profile,
            deep: paused ? undefined : live && deep,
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
      window.scrollTo(0, 0);
      setResult(d);
      sessionStorage.setItem("scout.run", d.id);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Connection failed");
    } finally {
      setBusy(false);
    }
  }
  const home = !result && !library;
  const protectedMode = temporary && source === "Adzuna";
  const live = source === "Adzuna" && (!temporary || !!code);
  const prompts = live
    ? ["Data Analyst, Bangalore", "Engineer, Texas", "Product Manager, London"]
    : [
        "Software Engineer, Berlin",
        "Developer, Berlin",
        "Product Engineer, Berlin",
      ];
  return (
    <>
      <header>
        <nav>
          <button className="brand" disabled={busy} onClick={() => reset()}>
            <img src="/scout.svg" width={36} height={36} alt="" />
            Scout
          </button>
          <div className="tabs">
            <button
              disabled={busy}
              aria-current={!library && !complete ? "page" : undefined}
              onClick={() => reset()}
            >
              <Compass />
              Research
            </button>
            <button
              disabled={busy}
              aria-current={library || complete ? "page" : undefined}
              onClick={() => reset(true)}
            >
              <FolderOpen />
              Brief library
            </button>
          </div>
          <span
            className="source"
            title={
              live && provider ? "Configured with " + provider : "Preview provider"
            }
          >
            <i className={live ? "on" : ""} />
            {live
              ? "Adzuna · " + provider
              : source
                ? "Arbeitnow preview"
                : "Connecting…"}
          </span>
          <button
            className="help"
            aria-label="How it works"
            onClick={() => document.querySelector("dialog")?.showModal()}
          >
            <CircleHelp />
          </button>
        </nav>
      </header>
      {temporary && <div className="demo-note">
        <span>{live ? "Groq + Adzuna · One page per approved search." : "Public preview · German listings and keyword matching."} Runs are temporary.</span>
        {protectedMode && <label>Live access <input type="password" autoComplete="off" placeholder="Private code" aria-label="Live access code" disabled={busy} value={code} maxLength={80} onChange={e=>setCode(e.target.value.trim())}/></label>}
      </div>}
      <dialog>
        <div className="row">
          <h2>How Scout works</h2>
          <button
            aria-label="Close guide"
            onClick={() => document.querySelector("dialog")?.close()}
          >
            <X />
          </button>
        </div>
        <p>
          Enter a role and location. Scout asks about missing details and gives
          you the option to review the search plan.
        </p>
        <p>
          {live
            ? provider +
              " interprets your request and helps identify skills in Adzuna listings. Searches use API quota. Repeated listing searches can reuse data for 15 minutes."
            : "This preview searches a single page of mostly German listings by exact phrase. Skills are keyword matches."}
        </p>
        <p>
          Each source counts once per skill. Pay recommendations require at
          least 15 usable salaries and 25% coverage. Hiring outlook estimates
          demand from ads. Candidate supply is unknown.
        </p>
        <p>
          Up to 30 recent brief links stay in this browser. The local server
          stores searches and reports. Use sample briefs to explore without
          making API calls.
        </p>
      </dialog>
      <main>
        {error && <p role="alert">{error}</p>}
        {library ? (
          <Library full open={open} busy={busy} />
        ) : complete && result ? (
          <Dashboard
            key={result.id}
            result={result}
            back={() => reset(true)}
            start={() => reset()}
          />
        ) : (
          <>
            <div className={"hero " + (!home ? "secondary" : "")}>
              <Terrain />
              <div className="intro">
                <div className="eyebrow">
                  <span />
                  {reviewing
                    ? result?.remembered ? "Saved plan · Review before running" : "Search settings"
                    : paused
                      ? "Clarification"
                      : "Talent market research"}
                </div>
                <h1>
                  {reviewing ? (
                    "Review your plan"
                  ) : paused ? (
                    "Refine your search"
                  ) : (
                    <>
                      Who are you <em>hiring?</em>
                    </>
                  )}
                </h1>
                {reviewing && result ? (
                  <Review
                    key={result.revision}
                    hosted={temporary}
                    live={live || !!result.plan.country}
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
                        <p>Include your answers in the full request below.</p>
                      </>
                    ) : (
                      <p>
                        See who’s hiring, what they pay and which skills matter.
                      </p>
                    )}
                    <form
                      className="composer"
                      onSubmit={(e) => {
                        e.preventDefault();
                        submit();
                      }}
                    >
                      <label className="request">
                        <Search size={21} />
                        <input
                          aria-label="Hiring request"
                          disabled={busy}
                          value={query}
                          onChange={(e) => setQuery(e.target.value)}
                          maxLength={600}
                          placeholder="Enter a role and location"
                        />
                      </label>
                      <div className="row">
                        {!paused ? (
                          <label className="opt">
                            <input
                              type="checkbox"
                              checked={review || (temporary && live)}
                              onChange={(e) => setReview(e.target.checked)}
                              disabled={busy || (temporary && live)}
                            />
                            Review plan first
                          </label>
                        ) : (
                          <span />
                        )}
                        <button
                          className="primary"
                          disabled={busy || query.trim().length < 2}
                        >
                          {busy
                            ? "Researching…"
                            : paused
                              ? "Continue"
                              : "Start research"}
                          {busy ? (
                            <LoaderCircle className="spin" />
                          ) : (
                            <ArrowRight />
                          )}
                        </button>
                      </div>
                      {!paused && (review || live) && (
                        <details className="options">
                          <summary>Search options{live && deep ? " · Deep search" : ""}{review && remember ? " · Memory on" : ""}</summary>
                          {live && !temporary && <label><input type="checkbox" checked={deep} disabled={busy} onChange={e => setDeep(e.target.checked)} /> Deep search · up to 5 initial pages, uses more quota</label>}
                          {review && <label><input type="checkbox" checked={remember} disabled={busy} onChange={e => setRemember(e.target.checked)} /> Save and reuse approved plans for matching requests</label>}
                        </details>
                      )}
                    </form>
                    {home && (
                      <div className="prompts">
                        <span>Try</span>
                        {prompts.slice(0, 2).map((x) => (
                          <button
                            key={x}
                            disabled={busy}
                            onClick={() => {
                              setQuery(x);
                              document
                                .querySelector<HTMLInputElement>(
                                  ".request input",
                                )
                                ?.focus();
                            }}
                          >
                            {x}
                          </button>
                        ))}
                      </div>
                    )}
                  </>
                )}
              </div>
            </div>
            {busy && (
              <div className="working" role="status">
                <LoaderCircle className="spin" />
                {steps.at(-1) || "Preparing research…"}
              </div>
            )}
            {home && <Library full={false} open={open} busy={busy} />}
          </>
        )}
      </main>
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
