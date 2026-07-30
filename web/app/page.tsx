import Link from "next/link";
import { getKpis, getCustomers, getSuppliers, eur, pct, type RiskBand } from "@/lib/api";
import { Kpi, AttentionList, BandMix, MoreLink } from "@/components/ui";
import { PageHeader, Callout } from "@/components/page-header";
import { IconMoney, IconAlert, IconUsers, IconTruck, IconEye } from "@/components/icons";

export const dynamic = "force-dynamic";

const BANDS: RiskBand[] = ["Critical", "High", "Watch", "Low"];
const LATE_THRESHOLD = 90; // on-time % below which a supplier counts as a problem

export default async function Dashboard() {
  const [kpis, all, suppliers] = await Promise.all([
    getKpis(),
    getCustomers("?limit=500"),   // 387 rows today; the endpoint caps at 500
    getSuppliers(),
  ]);

  // Everything below is derived from the active run - no second source, no estimates.
  const mix = BANDS.map((b) => {
    const rows = all.filter((r) => r.risk_band === b);
    return {
      band: b,
      count: rows.length,
      revenue: rows.reduce((s, r) => s + (r.revenue_at_risk_eur ?? 0), 0),
    };
  });

  const book = all.reduce((s, r) => s + (r.annual_revenue_eur ?? 0), 0);
  const attention = all
    .filter((r) => r.risk_band === "Critical" || r.risk_band === "High")
    .slice(0, 6);
  const problem = suppliers.filter((s) => (s.on_time_pct ?? 100) < LATE_THRESHOLD);
  const worst = suppliers[0];

  return (
    <>
      <PageHeader
        eyebrow="Home screen"
        title="Who needs attention right now"
        aside={<MoreLink href="/actions">See what to do</MoreLink>}
      >
        Scored {kpis.scored_at ?? "—"} by model {kpis.model_version ?? "—"}. Every figure below
        comes from the active scoring run.
      </PageHeader>

      <Callout title="What you're looking at" icon={IconEye}>
        Four headline numbers, the customers who need attention, and how the whole book splits
        across risk bands. Nothing here is cached — each load reads the serving tables directly.
      </Callout>

      <div className="grid sm:grid-cols-2 xl:grid-cols-4 gap-4 mt-6">
        <Kpi
          icon={IconMoney} tone="bad"
          label="Revenue at risk" value={eur(kpis.revenue_at_risk_eur)}
          note={book ? `${pct(kpis.revenue_at_risk_eur / book, 1)} of book` : undefined}
          hint="Yearly revenue we could lose if the at-risk customers stop buying."
        />
        <Kpi
          icon={IconAlert} tone="alert"
          label="Profit at risk" value={eur(kpis.margin_at_risk_eur)}
          note={kpis.revenue_at_risk_eur
            ? `${pct(kpis.margin_at_risk_eur / kpis.revenue_at_risk_eur)} margin` : undefined}
          hint="The profit portion of that revenue, at each customer's own margin."
        />
        <Kpi
          icon={IconUsers} tone="warn"
          label="Need attention" value={String(kpis.at_risk_customers)}
          note={`of ${kpis.customers_scored} scored`}
          hint="Customers the model puts in the High or Critical band."
        />
        <Kpi
          icon={IconTruck} tone="teal"
          label="Problem suppliers" value={String(problem.length)}
          note={worst?.on_time_pct != null ? `${worst.on_time_pct}% worst` : undefined}
          hint={`Suppliers delivering on time less than ${LATE_THRESHOLD}% of the time.`}
        />
      </div>

      <div className="grid xl:grid-cols-[1.55fr_1fr] gap-5 mt-5">
        <section className="panel">
          <div className="panel-head">
            <div>
              <h2 className="panel-title">Customers who need attention</h2>
              <p className="text-ink3 text-[12.5px] mt-1.5">
                Highest risk first · select a name for the full story
              </p>
            </div>
            <MoreLink href="/customers">All customers</MoreLink>
          </div>
          <AttentionList rows={attention} />
        </section>

        <section className="panel">
          <div className="panel-head">
            <div>
              <h2 className="panel-title">Where the risk sits</h2>
              <p className="text-ink3 text-[12.5px] mt-1.5">
                One scoring run so far — no trend to plot yet
              </p>
            </div>
          </div>
          <BandMix bands={mix} total={all.length} />
        </section>
      </div>

      <section className="panel mt-5">
        <div className="panel-head">
          <div>
            <h2 className="panel-title">Least reliable suppliers</h2>
            <p className="text-ink3 text-[12.5px] mt-1.5">
              Late delivery is one of the four driver groups behind these scores
            </p>
          </div>
          <MoreLink href="/suppliers">All suppliers</MoreLink>
        </div>
        <ul>
          {suppliers.slice(0, 4).map((s) => {
            const late = (s.on_time_pct ?? 100) < LATE_THRESHOLD;
            return (
              <li key={s.supplier_id}
                  className="px-5 py-4 flex items-center gap-5 border-b border-line last:border-b-0">
                <div className="min-w-0 flex-1">
                  <div className="font-display font-extrabold text-[14.5px] truncate">
                    {s.supplier_name}
                  </div>
                  <div className="font-mono text-[11.5px] text-ink3 mt-1">
                    {s.customers_served} customers · {s.lines_90d} lines in 90d
                  </div>
                </div>
                <div className="w-[160px] shrink-0 hidden sm:block">
                  <div className="h-[6px] rounded-full bg-surface2 overflow-hidden">
                    <div className={`h-full rounded-full ${late ? "bg-bad" : "bg-good"}`}
                         style={{ width: `${s.on_time_pct ?? 0}%` }} />
                  </div>
                </div>
                <div className={`font-mono text-[13px] font-semibold tabular-nums w-[56px]
                                 text-right ${late ? "text-bad" : "text-good"}`}>
                  {s.on_time_pct}%
                </div>
                <div className="font-mono text-[13px] tabular-nums w-[104px] text-right
                                hidden md:block">
                  {eur(s.revenue_at_risk_eur)}
                </div>
              </li>
            );
          })}
        </ul>
      </section>

      <p className="text-[12px] text-ink3 mt-6">
        Model {kpis.model_version ?? "—"} ·{" "}
        <Link href="/customers" className="underline underline-offset-2">
          {kpis.customers_scored} customers
        </Link>{" "}
        scored on {kpis.scored_at ?? "—"}
      </p>
    </>
  );
}
