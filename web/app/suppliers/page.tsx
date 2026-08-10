import { getSuppliers, eur } from "@/lib/api";
import { PageHeader } from "@/components/page-header";
import { EmptyState } from "@/components/ui";
import { Pagination } from "@/components/customer-filters";

export const dynamic = "force-dynamic";

const PAGE_SIZE = 25;

type SearchParams = Record<string, string | string[] | undefined>;

function parsePage(value: string | string[] | undefined): number {
  const raw = Array.isArray(value) ? value[0] : value;
  const n = Number.parseInt(raw ?? "", 10);
  return Number.isFinite(n) && n > 0 ? n : 1;
}

export default async function Suppliers({ searchParams }: { searchParams: SearchParams }) {
  // 205 suppliers is one small indexed SELECT, so the page holds the full list
  // and slices it. Unlike the customer table there is no filter to push down,
  // and slicing here keeps the totals exact rather than sampling a window.
  const all = await getSuppliers();

  const lastPage = Math.max(1, Math.ceil(all.length / PAGE_SIZE));
  const page = Math.min(parsePage(searchParams.page), lastPage);
  const rows = all.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE);

  return (
    <>
      <PageHeader
        eyebrow="Supplier impact"
        title="Which suppliers touch our at-risk revenue"
        aside={
          <span className="font-mono text-[12px] text-ink3">
            {all.length} suppliers · most exposed first
          </span>
        }
      >
        Each supplier is linked to customers through the items they supply.
      </PageHeader>

      {all.length === 0 ? (
        <EmptyState
          title="No supplier impact for this run"
          body={<>Run <code className="font-mono">ml/score_bridge.py</code> to rebuild it.</>}
        />
      ) : (
        <div className="panel mt-6">
          <div className="overflow-x-auto">
            <table className="w-full border-collapse min-w-[760px]">
              <thead>
                <tr>
                  <th className="th">Supplier</th>
                  <th className="th text-right">Lines, 90d</th>
                  <th className="th text-right">Customers served</th>
                  <th className="th text-right">Revenue exposed</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((s) => (
                  <tr key={s.supplier_id} className="hover:bg-surface2/70 transition-colors">
                    <td className="td font-display font-bold text-[14px]">{s.supplier_name}</td>
                    <td className="td text-right font-mono text-[13px] tabular-nums">
                      {s.lines_90d?.toLocaleString("de-DE") ?? "—"}
                    </td>
                    <td className="td text-right font-mono text-[13px] tabular-nums">
                      {s.customers_served?.toLocaleString("de-DE") ?? "—"}
                    </td>
                    <td className="td text-right font-mono text-[13px] font-semibold tabular-nums">
                      {eur(s.revenue_at_risk_eur)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {all.length > PAGE_SIZE && (
        <Pagination page={page} pageSize={PAGE_SIZE} total={all.length} unit="suppliers"
                    hrefFor={(p) => (p > 1 ? `/suppliers?page=${p}` : "/suppliers")} />
      )}

      <p className="text-[12px] text-ink3 mt-4 max-w-[80ch] leading-relaxed">
        Revenue exposed is the at-risk revenue of every customer who bought an item this supplier
        supplies — the same euro appears under every supplier of that item, so the column does not
        sum to the book. Where an item has several possible suppliers the source data no longer
        records which one filled the order, so lines are counted against each of them: treat
        “Lines, 90d” as an upper bound.
      </p>
    </>
  );
}
