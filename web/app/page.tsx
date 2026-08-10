import Link from "next/link";
import { getKpis, getCustomers, getCustomerSummary, getSuppliers, eur, pct } from "@/lib/api";
import { Kpi, AttentionList, BandMix, MoreLink } from "@/components/ui";
import { PageHeader, Callout } from "@/components/page-header";
import { IconMoney, IconAlert, IconUsers, IconTruck, IconEye } from "@/components/icons";

export const dynamic = "force-dynamic";

export default async function Dashboard() {
  // The band mix and the book total are aggregated in Postgres over the whole
  // run. Counting a page of rows here instead only describes that page - with
  // 20k customers scored, the first 500 rows are all Critical and the mix lies.
  const [kpis, summary, attention, suppliers] = await Promise.all([
    getKpis(),
    getCustomerSummary(),
    getCustomers({ limit: 6 }),   // highest risk first - the attention list
    getSuppliers(),
  ]);

  const mix = summary.bands.map((b) => ({
    band: b.risk_band,
    count: b.customers,
    revenue: b.revenue_at_risk_eur,
  }));

  const book = summary.book_revenue_eur;
  // On-time delivery is not derivable from this dataset (see the suppliers
  // page), so the fourth KPI counts exposure instead of reliability - a count
  // of suppliers "below 90% on time" would be a hard-coded zero.
  const exposed = suppliers.filter((s) => (s.revenue_at_risk_eur ?? 0) > 0);
  const mostExposed = suppliers[0];
  const topExposure = mostExposed?.revenue_at_risk_eur ?? 0;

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
          label="Exposed suppliers" value={String(exposed.length)}
          note={mostExposed ? `${eur(mostExposed.revenue_at_risk_eur)} top` : undefined}
          hint="Suppliers whose items are bought by customers we could lose."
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
          <BandMix bands={mix} total={summary.total} />
        </section>
      </div>

      <section className="panel mt-5">
        <div className="panel-head">
          <div>
            <h2 className="panel-title">Suppliers with the most exposure</h2>
            <p className="text-ink3 text-[12.5px] mt-1.5">
              At-risk revenue reaching them through the items they supply
            </p>
          </div>
          <MoreLink href="/suppliers">All suppliers</MoreLink>
        </div>
        <ul>
          {suppliers.slice(0, 4).map((s) => {
            // Bar is share of the top supplier's exposure - a relative read,
            // since there is no on-time rate to plot against.
            const share = topExposure
              ? ((s.revenue_at_risk_eur ?? 0) / topExposure) * 100
              : 0;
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
                    <div className="h-full rounded-full bg-alert"
                         style={{ width: `${Math.max(2, share)}%` }} />
                  </div>
                </div>
                <div className="font-mono text-[13px] tabular-nums w-[104px] text-right">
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
