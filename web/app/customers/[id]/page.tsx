import Link from "next/link";
import { notFound } from "next/navigation";
import { getCustomer, eur, pct } from "@/lib/api";
import { DriverBars, RiskBadge } from "@/components/ui";
import { IconBulb } from "@/components/icons";

export const dynamic = "force-dynamic";

export default async function CustomerDetail({ params }: { params: { id: string } }) {
  let c;
  try {
    c = await getCustomer(params.id);
  } catch {
    notFound();
  }

  const facts = [
    ["Yearly revenue", eur(c.annual_revenue_eur)],
    ["Revenue at risk", eur(c.revenue_at_risk_eur)],
    ["Profit at risk", eur(c.margin_at_risk_eur)],
    ["Margin", pct(c.margin_pct, 1)],
    ["Days since last order", String(c.days_since_last_order ?? "—")],
    ["Their usual order gap", c.median_order_gap_days ? `${c.median_order_gap_days} days` : "—"],
    ["Late deliveries, last 90d", pct(c.late_rate_90d)],
  ] as const;

  return (
    <>
      <div className="pb-8">
        <Link href="/customers" className="link-quiet">← Back to all customers</Link>
        <div className="flex flex-wrap items-center gap-3.5 mt-4">
          <h1 className="text-[32px] font-extrabold leading-none">{c.customer_name}</h1>
          <RiskBadge band={c.risk_band} />
        </div>
        <p className="text-ink2 mt-3 text-[14.5px]">
          {c.company} · {c.region} ·{" "}
          <span className="font-mono text-[13px] text-ink3">{c.customer_id}</span>
        </p>
      </div>

      <div className="grid lg:grid-cols-3 gap-5">
        <div className="panel p-6 flex flex-col">
          <div className="stat-label">Risk of leaving</div>
          <div className="font-display text-[52px] font-extrabold leading-none mt-3 tabular-nums">
            {pct(c.churn_prob)}
          </div>
          <div className="h-2 rounded-full bg-surface2 overflow-hidden mt-5">
            <div className="h-full rounded-full bg-bad"
                 style={{ width: `${Math.min(100, c.churn_prob * 100)}%` }} />
          </div>
          <p className="text-[13px] text-ink2 mt-auto pt-5 leading-snug">
            Share of trees in the forest predicting no order in the next 90 days. Use it to
            rank accounts, not as a calibrated likelihood.
          </p>
        </div>

        <div className="panel lg:col-span-2">
          <div className="panel-head">
            <h2 className="panel-title">Why the risk is high</h2>
            <span className="font-mono text-[11px] text-ink3">share of the push upward</span>
          </div>
          <div className="p-6">
            <DriverBars drivers={c.drivers} />
          </div>
        </div>
      </div>

      <div className="card mt-5 p-5 flex gap-4 border-l-[3px] border-l-accent">
        <span className="w-9 h-9 shrink-0 rounded-[10px] grid place-items-center
                         bg-accentBg text-accent">
          <IconBulb />
        </span>
        <div>
          <h2 className="font-display font-extrabold text-[14.5px]">Recommended action</h2>
          <p className="text-ink2 mt-1 text-[14px]">{c.recommended_action ?? "No action recorded."}</p>
        </div>
      </div>

      <div className="panel mt-5">
        <div className="panel-head">
          <h2 className="panel-title">The numbers behind it</h2>
          <span className="font-mono text-[11px] text-ink3">scored {c.scored_at ?? "—"}</span>
        </div>
        <table className="w-full border-collapse">
          <tbody>
            {facts.map(([k, v]) => (
              <tr key={k} className="hover:bg-surface2/70 transition-colors">
                <td className="td text-[13.5px] text-ink2 w-1/2">{k}</td>
                <td className="td text-right font-mono text-[13px] tabular-nums font-semibold">
                  {v}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
