import { useState } from "react";
type Evidence = { name: string; postings: number[]; confidence: string };
export type Market = {
  skills: Evidence[];
  employers: Evidence[];
  recent: number[];
  dated: number;
  currency: string | null;
  salaries: Record<string, number>;
  median_pay: number | null;
  middle_half: number[];
  assumptions: string[];
};
export function MarketPanel({ data, total }: { data: Market; total: number }) {
  const [expanded, setExpanded] = useState(false);
  const pay = (n: number) =>
    n.toLocaleString("en-US", { maximumFractionDigits: 0 });
  const count = Object.keys(data.salaries).length;
  return (
    <article>
      <div className="metrics">
        <div>
          Employers<b>{data.employers.length}</b>in this sample
        </div>
        <div>
          Last 7 days<b>{data.dated ? data.recent.length : "—"}</b>
          {data.dated} dated postings
        </div>
        <div>
          Median annual pay
          <b>
            {data.median_pay
              ? data.currency + " " + pay(data.median_pay)
              : "Unavailable"}
          </b>
          {data.currency
            ? count +
              " of " +
              total +
              " usable (" +
              Math.round((count / total) * 100) +
              "%)"
            : "No structured pay"}
        </div>
      </div>
      {data.middle_half.length > 0 && (
        <p>
          Middle 50% · {data.currency} {data.middle_half.map(pay).join(" – ")}
        </p>
      )}
      <div className="panel">
        <h3>Skills mentioned</h3>
        {data.skills.length === 0 && (
          <p>No skills detected in the available text.</p>
        )}
        {data.skills.slice(0, expanded ? undefined : 6).map((s) => (
          <details key={s.name}>
            <summary>
              {s.name}
              <span className="stat">
                {s.postings.length} of {total} · {s.confidence} confidence
              </span>
              <progress max={total} value={s.postings.length} />
            </summary>
            <section>
              {s.postings.map((id) => (
                <a key={id} href={"#job-" + id}>
                  #{id}
                </a>
              ))}
            </section>
          </details>
        ))}
        {data.skills.length > 6 && (
          <button onClick={() => setExpanded(!expanded)}>
            {expanded ? "Show fewer" : "All " + data.skills.length + " skills"}
          </button>
        )}
      </div>
      <div className="panel">
        <h3>Top employers</h3>
        {data.employers.slice(0, 5).map((e) => (
          <p key={e.name}>
            {e.name} · {e.postings.length}
          </p>
        ))}
        <details>
          <summary>How we counted</summary>
          {data.assumptions.map((note) => (
            <p key={note}>{note}</p>
          ))}
        </details>
      </div>
      <h3>Source postings</h3>
    </article>
  );
}
