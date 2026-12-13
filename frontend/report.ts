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
export function download(data: string, ext: string, type: string) {
  const link = document.createElement("a");
  const url = URL.createObjectURL(new Blob([data], { type }));
  link.href = url;
  link.download = "talent-market-brief." + ext;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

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
