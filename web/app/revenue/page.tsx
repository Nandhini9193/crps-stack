import Link from "next/link";
import { getRevenueAtRisk, eur } from "@/lib/api";
import { Kpi, RiskBar, RiskBadge } from "@/components/ui";
import { PageHeader } from "@/components/page-header";
import { IconMoney, IconAlert } from "@/components/icons";

export const dynamic = "force-dynamic";

export default async function Revenue() {
  const { rows, totals } = await getRevenueAtRisk(50);
  const shown = rows.reduce((s, r) => s + (r.revenue_at_risk_eur ?? 0), 0);
  const concentration = totals.revenue_at_risk_eur
    ? (shown / totals.revenue_at_risk_eur) * 100 : 0;

  return (
    <>
      <PageHeader eyebrow="Money at risk" title="What the risk is worth">
        Each customer&apos;s yearly revenue multiplied by their calibrated churn probability.
        Calibration is what makes these euros addable.
      </PageHeader>

      <div className="grid sm:grid-cols-2 xl:grid-cols-4 gap-4">
        <Kpi
          icon={IconMoney} tone="bad"
          label="Revenue at risk" value={eur(totals.revenue_at_risk_eur)}
          hint="Summed across every scored customer, not just the at-risk ones."
        />
        <Kpi
          icon={IconAlert} tone="alert"
          label="Profit at risk" value={eur(totals.margin_at_risk_eur)}
          note={totals.revenue_at_risk_eur
            ? `${((totals.margin_at_risk_eur / totals.revenue_at_risk_eur) * 100).toFixed(0)}% margin`
            : undefined}
          hint="The same sum taken at each customer's own margin."
        />
      </div>

      <section className="panel mt-8">
        <div className="panel-head">
          <div>
            <h2 className="panel-title">Largest exposures first</h2>
            <p className="text-ink3 text-[12.5px] mt-1.5">
              These {rows.length} accounts carry {concentration.toFixed(0)}% of the total exposure
            </p>
          </div>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full border-collapse min-w-[820px]">
            <thead>
              <tr>
                <th className="th">Customer</th>
                <th className="th">Type</th>
                <th className="th text-right">Yearly value</th>
                <th className="th w-[190px]">Risk of leaving</th>
                <th className="th">Status</th>
                <th className="th text-right">Revenue at risk</th>
                <th className="th text-right">Profit at risk</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.customer_id} className="hover:bg-surface2/70 transition-colors">
                  <td className="td">
                    <Link href={`/customers/${r.customer_id}`}
                          className="font-display font-bold text-[14px] hover:text-accentInk">
                      {r.customer_name}
                    </Link>
                    <div className="font-mono text-[11px] text-ink3 mt-0.5">{r.customer_id}</div>
                  </td>
                  <td className="td text-[13px] text-ink2">{r.company ?? "—"}</td>
                  <td className="td text-right font-mono text-[13px] tabular-nums">
                    {eur(r.annual_revenue_eur)}
                  </td>
                  <td className="td"><RiskBar prob={r.churn_prob} band={r.risk_band} /></td>
                  <td className="td"><RiskBadge band={r.risk_band} /></td>
                  <td className="td text-right font-mono text-[13px] font-semibold tabular-nums">
                    {eur(r.revenue_at_risk_eur)}
                  </td>
                  <td className="td text-right font-mono text-[13px] tabular-nums text-ink2">
                    {eur(r.margin_at_risk_eur)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </>
  );
}
