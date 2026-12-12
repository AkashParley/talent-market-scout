type Brief = {
  summary: string;
  insights: {
    finding: string;
    confidence: string;
    supporting_postings: number;
    source_ids: number[];
  }[];
  recommendations: {
    suggested_title: string;
    salary_band: string;
    priority_skills: string[];
  };
  hiring_outlook: { category: string; reason: string };
  run_notes: {
    original_request: string;
    clarifications: { questions: string[]; answer: string }[];
    search_rounds: number;
    postings_analysed: number;
    assumptions: string[];
  };
  sources: string[];
};
export type ReportFields = { brief: Brief | null; markdown: string };
function download(data: string, ext: string, type: string) {
  const link = document.createElement("a");
  const url = URL.createObjectURL(new Blob([data], { type }));
  link.href = url;
  link.download = "talent-market-brief." + ext;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
export function BriefPanel({ brief, markdown }: ReportFields) {
  if (!brief) return null;
  const { recommendations: a, hiring_outlook: o, run_notes: r } = brief;
  return (
    <article className="panel">
      <h3>Market brief</h3>
      <p>{brief.summary}</p>
      <p>
        <b>Hiring outlook · {o.category}</b>
        <br />
        {o.reason}
      </p>
      <h4>Recommendations</h4>
      <p>
        Title · {a.suggested_title}
        <br />
        Salary · {a.salary_band}
        <br />
        Skills · {a.priority_skills.join(", ") || "Insufficient evidence"}
      </p>
      <details>
        <summary>Insights ({brief.insights.length})</summary>
        {brief.insights.map((i, k) => (
          <p key={k}>
            {i.finding}
            <br />
            {i.confidence} confidence · {i.supporting_postings} supporting
            postings
          </p>
        ))}
      </details>
      <details>
        <summary>Run notes</summary>
        <p>
          {r.original_request} · {r.search_rounds} completed search rounds
        </p>
        {r.clarifications.map((c, k) => (
          <p key={k}>
            {c.questions.join(" ")}
            <br />
            {c.answer}
          </p>
        ))}
        {r.assumptions.map((x) => (
          <p key={x}>{x}</p>
        ))}
      </details>
      <section>
        <button
          onClick={() =>
            download(JSON.stringify(brief, null, 2), "json", "application/json")
          }
        >
          Download JSON
        </button>
        <button onClick={() => download(markdown, "md", "text/markdown")}>
          Download Markdown
        </button>
      </section>
    </article>
  );
}
