import {
  ArrowUpRight,
  CodeXml,
  ChartNoAxesColumn,
  MapPin,
  Search,
  FileText,
} from "lucide-react";
import { useState } from "react";
import type { Result } from "./main";

export type RecordRow = {
  id: string;
  role: string;
  location: string;
  postings: number;
  employers: number;
  outlook: string;
};
export const examples: RecordRow[] = [
  {
    id: "clear",
    role: "Data Analyst",
    location: "Bangalore, India",
    postings: 49,
    employers: 44,
    outlook: "Competitive",
  },
  {
    id: "ambiguous",
    role: "Senior Software Engineer",
    location: "Austin, Texas",
    postings: 49,
    employers: 34,
    outlook: "Competitive",
  },
];
export function readHistory(): RecordRow[] {
  try {
    return JSON.parse(localStorage.getItem("scout.briefs") || "[]");
  } catch {
    return [];
  }
}
export function remember(d: Result) {
  if (!d.brief || !d.market || examples.some((r) => r.id === d.id)) return;
  const row = {
    id: d.id,
    role: d.plan.role,
    location: d.plan.location,
    postings: d.jobs.length,
    employers: d.market.employers.length,
    outlook: d.brief.hiring_outlook.reason.startsWith("Provisional")
      ? "Uncertain"
      : d.brief.hiring_outlook.category,
  };
  const history = readHistory();
  if (!history.some((x) => x.id === d.id)) {
    try {
      localStorage.setItem(
        "scout.briefs",
        JSON.stringify([row, ...history].slice(0, 30)),
      );
    } catch {
      /* Local storage may be disabled */
    }
  }
}
export function Library({
  full,
  open,
  busy,
}: {
  full: boolean;
  open: (id: string) => void;
  busy: boolean;
}) {
  const [filter, setFilter] = useState("");
  const history = readHistory();
  const match = (r: RecordRow) =>
    [r.role, r.location]
      .join(" ")
      .toLowerCase()
      .includes(filter.toLowerCase().trim());
  const group = (rows: RecordRow[], title: string) => (
    <section className="shelf">
      <div className="row">
        <h2>{title}</h2>
        {!full && (
          <span className="meta">Recorded searches · No API calls</span>
        )}
      </div>
      <div className="cards">
        {rows.filter(match).map((r) => {
          const Icon =
            r.id === "ambiguous"
              ? CodeXml
              : r.id === "clear"
                ? ChartNoAxesColumn
                : FileText;
          return (
            <button
              className="card"
              disabled={busy}
              key={r.id}
              onClick={() => open(r.id)}
            >
              <span className="row">
                <span className={"crest " + r.id}>
                  <Icon size={22} />
                </span>
                <span className="cardtitle">
                  {r.role}
                  <span className="meta">
                    <MapPin size={14} />
                    {r.location}
                  </span>
                </span>
                <ArrowUpRight size={19} />
              </span>
              <span className="numbers">
                <span>
                  <b>{r.postings}</b> Postings
                </span>
                <span>
                  <b>{r.employers}</b> Employers
                </span>
                <span>
                  <i />
                  {r.outlook}
                </span>
              </span>
            </button>
          );
        })}
      </div>
    </section>
  );
  return (
    <>
      {full && (
        <>
          <div className="row library-head">
            <h1>Brief library</h1>
            <label className="filter">
              <Search size={17} />
              <input
                aria-label="Search briefs"
                value={filter}
                placeholder="Filter by role or location"
                onChange={(e) => setFilter(e.target.value)}
              />
            </label>
          </div>
          {history.some(match)
            ? group(history, "On this browser")
            : !filter && (
                <p>Completed searches will appear here on this browser.</p>
              )}
        </>
      )}
      {examples.some(match) && group(examples, "Sample briefs")}
      {full && ![...examples, ...history].some(match) && (
        <p>No briefs match this filter.</p>
      )}
    </>
  );
}
