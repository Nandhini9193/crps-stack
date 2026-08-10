import Link from "next/link";
import { getActions, eur, pct } from "@/lib/api";
import { RiskBadge, EmptyState } from "@/components/ui";
import { PageHeader } from "@/components/page-header";

export const dynamic = "force-dynamic";

export default async function Actions() {
  const rows = await getActions();
  const exposure = rows.reduce((s, a) => s + (a.revenue_at_risk_eur ?? 0), 0);

  return (
    <>
      <PageHeader
        eyebrow="What to do"
        title="Not just who is at risk — the next step"
        aside={
          rows.length ? (
            <div className="text-right">
              <div className="stat-label">On the line</div>
              <div className="font-display text-[22px] font-extrabold mt-1 tabular-nums">
                {eur(exposure)}
              </div>
            </div>
          ) : undefined
        }
      >
        One recommended action per at-risk account, ordered by the revenue on the line.
      </PageHeader>

      {rows.length === 0 ? (
        <EmptyState
          title="Nothing needs action right now"
          body="No customer is scored High or Critical."
        />
      ) : (
        <ol className="space-y-3">
          {rows.map((a, i) => (
            <li key={a.customer_id} className="card p-5 flex gap-5">
              <span className="hidden sm:grid w-8 h-8 shrink-0 place-items-center rounded-full
                               bg-surface2 border border-line font-mono text-[12px]
                               font-semibold text-ink3">
                {i + 1}
              </span>
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-3">
                  <Link href={`/customers/${a.customer_id}`}
                        className="font-display font-extrabold text-[16px] hover:text-accentInk">
                    {a.customer_name}
                  </Link>
                  <RiskBadge band={a.risk_band} />
                  <span className="font-mono text-[12px] text-ink3">
                    {pct(a.churn_prob)} risk
                  </span>
                  <span className="ml-auto font-mono text-[13.5px] font-semibold tabular-nums">
                    {eur(a.revenue_at_risk_eur)} at risk
                  </span>
                </div>
                <div className="mt-3.5 flex flex-wrap gap-3 items-start">
                  <span className="inline-flex rounded-full bg-accentBg text-accentInk
                                   px-2.5 py-1 text-[11px] font-semibold shrink-0">
                    {a.top_driver ?? "Unknown driver"}
                  </span>
                  <p className="text-ink2 text-[14px] flex-1 min-w-[260px] leading-relaxed">
                    {a.recommended_action}
                  </p>
                </div>
              </div>
            </li>
          ))}
        </ol>
      )}
    </>
  );
}
