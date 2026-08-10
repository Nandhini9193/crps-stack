import type { BandCount } from "@/lib/api";
import { pct } from "@/lib/api";

/**
 * How the number in the "Risk of leaving" column is produced, and why the book
 * currently skews Critical.
 *
 * Collapsed by default - it answers a question you only ask once - but it does
 * not hide the caveat, because the headline caveat sits outside the fold.
 */

const CUTOFFS: Array<{ band: string; range: string; dot: string }> = [
  { band: "Low", range: "0 – 25%", dot: "bg-good" },
  { band: "Watch", range: "25 – 50%", dot: "bg-warn" },
  { band: "High", range: "50 – 75%", dot: "bg-alert" },
  { band: "Critical", range: "75 – 100%", dot: "bg-bad" },
];

const STEPS: Array<{ title: string; body: string }> = [
  {
    title: "1 · Freeze the clock",
    body: `Every feature is measured as of a snapshot date set 90 days before the
           last order in the data. Nothing after that date is visible to the model,
           so it cannot learn from the future it is being asked to predict.`,
  },
  {
    title: "2 · Describe the customer",
    body: `32 behavioural features per account: order count, revenue, margin and
           quantity over rolling 30, 90, 180 and 365-day windows, plus tenure,
           days since last order, average shipping lag, late shipments, product
           breadth and region.`,
  },
  {
    title: "3 · Learn what leaving looked like",
    body: `A customer is labelled churned if they placed no order at all in the 90
           days after the snapshot. A random forest is fitted on that label, and
           scored on a held-out split it never saw during fitting.`,
  },
  {
    title: "4 · Turn the vote into a percentage",
    body: `The score is the share of trees in the forest that vote "will not order
           again". 0.82 means 82% of trees agreed - it is a ranking signal, not a
           measured frequency.`,
  },
];

export function ScoreMethod({ bands, total }: { bands: BandCount[]; total: number }) {
  const critical = bands.find((b) => b.risk_band === "Critical")?.customers ?? 0;
  const criticalShare = total ? critical / total : 0;

  return (
    <details open className="card p-0 group">
      <summary className="flex items-center gap-3 px-5 py-4 cursor-pointer list-none
                          select-none">
        <span className="w-9 h-9 shrink-0 rounded-[10px] grid place-items-center
                         bg-accentBg text-accent font-display font-extrabold text-[15px]">
          ?
        </span>
        <span className="min-w-0">
          <span className="block font-display font-extrabold text-[14.5px]">
            How this score is calculated
          </span>
          <span className="block text-ink2 text-[13px] mt-0.5">
            Four steps, 32 features, and why {pct(criticalShare)} of the book currently
            reads Critical.
          </span>
        </span>
        <span className="ml-auto shrink-0 font-mono text-[11px] text-ink3
                         group-open:hidden">
          Show
        </span>
        <span className="ml-auto shrink-0 font-mono text-[11px] text-ink3 hidden
                         group-open:inline">
          Hide
        </span>
      </summary>

      <div className="border-t border-line px-5 py-5">
        <ol className="grid md:grid-cols-2 gap-x-8 gap-y-5">
          {STEPS.map((s) => (
            <li key={s.title}>
              <div className="font-display font-bold text-[13px] text-accentInk">
                {s.title}
              </div>
              <p className="text-ink2 text-[13px] mt-1 leading-relaxed">{s.body}</p>
            </li>
          ))}
        </ol>

        <div className="mt-6 pt-5 border-t border-line">
          <div className="font-display font-bold text-[13px]">Where the bands cut</div>
          <ul className="flex flex-wrap gap-x-7 gap-y-2 mt-2.5">
            {CUTOFFS.map((c) => (
              <li key={c.band} className="flex items-center gap-2 text-[13px]">
                <span className={`w-2.5 h-2.5 rounded-full shrink-0 ${c.dot}`} />
                <span className="font-display font-bold">{c.band}</span>
                <span className="font-mono text-[12px] text-ink3 tabular-nums">
                  {c.range}
                </span>
              </li>
            ))}
          </ul>
        </div>

        <p className="mt-5 pt-4 border-t border-line text-[12.5px] text-ink2 leading-relaxed">
          <strong className="font-display font-extrabold text-ink">
            Read these as a ranking, not as odds.
          </strong>{" "}
          68% of the training rows are labelled churned, and the forest&rsquo;s output is
          not calibrated against observed frequencies, so the probabilities bunch near
          the top and {pct(criticalShare)} of accounts land in Critical. Sorting by this
          column tells you who to call first, which is what the screen is for. Treating
          89% as &ldquo;89 out of 100 will leave&rdquo; is not supported yet &mdash; that
          needs a calibration step on the scoring job.
        </p>
      </div>
    </details>
  );
}
