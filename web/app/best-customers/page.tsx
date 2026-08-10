import Link from "next/link";
import { getCustomers, getCustomerSummary, eur, pct } from "@/lib/api";
import { PageHeader } from "@/components/page-header";
import { EmptyState, RiskBadge } from "@/components/ui";
import { Pagination } from "@/components/customer-filters";

export const dynamic = "force-dynamic";

const PAGE_SIZE = 50;

type SearchParams = Record<string, string | string[] | undefined>;

function parsePage(value: string | string[] | undefined): number {
  const raw = Array.isArray(value) ? value[0] : value;
  const n = Number.parseInt(raw ?? "", 10);
  return Number.isFinite(n) && n > 0 ? n : 1;
}

export default async function BestCustomers({ searchParams }: { searchParams: SearchParams }) {
  const summary = await getCustomerSummary();

  const lastPage = Math.max(1, Math.ceil(summary.total / PAGE_SIZE));
  const page = Math.min(parsePage(searchParams.page), lastPage);

  const rows = await getCustomers({
    sort: "value",
    limit: PAGE_SIZE,
    offset: (page - 1) * PAGE_SIZE,
  });

  const rankOffset = (page - 1) * PAGE_SIZE;

  return (
    <>
      <PageHeader
        eyebrow="Best customers"
        title="Who brings in the most"
        aside={
          <span className="font-mono text-[12px] text-ink3">
            {summary.total} scored · highest revenue first
          </span>
        }
      >
        Ranked by yearly revenue. The risk column is the same churn score as everywhere
        else — a big account in a High band is the one worth protecting first.
      </PageHeader>

      {rows.length === 0 ? (
        <EmptyState
          title="No customers scored yet"
          body={<>Run <code className="font-mono">ml/score_bridge.py</code> to populate this.</>}
        />
      ) : (
        <div className="panel mt-6">
          <div className="overflow-x-auto">
            <table className="w-full border-collapse min-w-[860px]">
              <thead>
                <tr>
                  <th className="th w-[52px] text-right">#</th>
                  <th className="th">Customer</th>
                  <th className="th">Type</th>
                  <th className="th text-right">Yearly revenue</th>
                  <th className="th text-right">Margin</th>
                  <th className="th text-right">Yearly profit</th>
                  <th className="th text-right">Days quiet</th>
                  <th className="th">Risk</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r, i) => {
                  const profit = r.annual_revenue_eur != null && r.margin_pct != null
                    ? r.annual_revenue_eur * r.margin_pct
                    : null;
                  return (
                    <tr key={r.customer_id} className="hover:bg-surface2/70 transition-colors">
                      <td className="td text-right font-mono text-[12px] text-ink3 tabular-nums">
                        {rankOffset + i + 1}
                      </td>
                      <td className="td">
                        <Link href={`/customers/${r.customer_id}`}
                              className="font-display font-bold text-[14px] hover:text-accentInk">
                          {r.customer_name}
                        </Link>
                        <div className="font-mono text-[11px] text-ink3 mt-0.5">
                          {r.customer_id}
                        </div>
                      </td>
                      <td className="td text-[13px] text-ink2">{r.company ?? "—"}</td>
                      <td className="td text-right font-mono text-[13px] font-semibold
                                     tabular-nums">
                        {eur(r.annual_revenue_eur)}
                      </td>
                      <td className="td text-right font-mono text-[13px] tabular-nums text-ink2">
                        {pct(r.margin_pct, 1)}
                      </td>
                      <td className="td text-right font-mono text-[13px] tabular-nums">
                        {eur(profit)}
                      </td>
                      <td className="td text-right font-mono text-[13px] tabular-nums">
                        {r.days_since_last_order ?? "—"}
                      </td>
                      <td className="td"><RiskBadge band={r.risk_band} /></td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}

      <Pagination page={page} pageSize={PAGE_SIZE} total={summary.total} unit="customers"
                  hrefFor={(p) => (p > 1 ? `/best-customers?page=${p}` : "/best-customers")} />

      <p className="text-[12px] text-ink3 mt-4 max-w-[80ch] leading-relaxed">
        Yearly revenue is what the customer bought in the 365 days before the scoring snapshot.
        Yearly profit applies that customer&rsquo;s own margin rate to it — it is not a separate
        measurement.
      </p>
    </>
  );
}
