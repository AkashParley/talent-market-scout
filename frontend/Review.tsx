import { useState } from "react";
export type Plan = {
  questions: string[];
  role: string;
  location: string;
  variants: string[];
  country: string;
};
export function Review({
  plan,
  busy,
  approve,
  hosted,
  live,
}: {
  plan: Plan;
  busy: boolean;
  approve: (p: Plan) => void;
  hosted: boolean;
  live: boolean;
}) {
  const [draft, setDraft] = useState(plan);
  const [variants, setVariants] = useState(plan.variants.join(", "));
  const titles = variants
    .split(",")
    .map((x) => x.trim())
    .filter(Boolean);
  return (
    <form
      className="review"
      onSubmit={(e) => {
        e.preventDefault();
        approve({ ...draft, variants: titles });
      }}
    >
      <fieldset disabled={busy}>
        {(["role", "location"] as const).map((k) => (
          <label key={k}>
            {k === "role" ? "Job title" : "Location"}
            <input
              required
              minLength={2}
              maxLength={120}
              value={draft[k]}
              onChange={(e) => setDraft({ ...draft, [k]: e.target.value })}
            />
          </label>
        ))}
        {live && (
          <>
            <label>
              Country code
              <input
                required
                pattern="[a-z]{2}"
                maxLength={2}
                value={draft.country}
                onChange={(e) =>
                  setDraft({ ...draft, country: e.target.value.toLowerCase() })
                }
              />
            </label>
            <label>
              Alternate titles for retries
              <input
                value={variants}
                onChange={(e) => setVariants(e.target.value)}
              />
            </label>
          </>
        )}
      </fieldset>
      <p>
        {live
          ? hosted ? "One page of up to 50 postings. Automatic expansion is off to conserve the Adzuna trial." : "Enter up to four comma-separated alternatives. Update them if you change the role. Search starts at 30 days and may widen to 45 and 60 days for fewer than 30 matches."
          : "Scout will match these phrases against one page of Arbeitnow listings. The target is 30 unique postings."}
      </p>
      {titles.length > 4 && (
        <p role="alert">Keep up to four alternate titles.</p>
      )}
      <button className="primary" disabled={busy || titles.length > 4}>
        {busy ? "Research in progress…" : "Approve and search →"}
      </button>
    </form>
  );
}

export async function readEvents(
  response: Response,
  progress: (s: string) => void,
) {
  if (!response.ok || !response.body) {
    const error = await response.json();
    throw Error(
      typeof error.detail === "string"
        ? error.detail
        : "Check the search fields and retry.",
    );
  }
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let pending = "";
  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) throw Error("Stream ended early. Refresh to recover the run.");
      pending += value;
      const frames = pending.split("\n\n");
      pending = frames.pop()!;
      for (const frame of frames) {
        if (!frame.startsWith("data: ")) continue;
        const event = JSON.parse(frame.slice(6));
        if (event.type === "error") throw Error(event.value);
        if (event.type === "result") return event.value;
        progress(event.value);
      }
    }
  } finally {
    reader.releaseLock();
  }
}
