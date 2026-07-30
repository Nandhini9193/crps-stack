import { getSuppliers, eur } from "@/lib/api";
import { PageHeader } from "@/components/page-header";

export const dynamic = "force-dynamic";

const LATE_THRESHOLD = 90;

export default async function Suppliers() {
  const rows = await getSuppliers();
  return (
    <>
      <PageHeader eyebrow="Supplier impact" title="Which suppliers are costing us customers">
        A low on-time rate puts the customers and revenue shown here at risk. Least reliable first.
      </PageHeader>

      <div className="panel">
        <div className="overflow-x-auto">
          <table className="w-full border-collapse min-w-[760px]">
            <thead>
              <tr>
                <th className="th">Supplier</th>
                <th className="th w-[220px]">On-time delivery</th>
                <th className="th text-right">Lines, 90d</th>
                <th className="th text-right">Customers served</th>
                <th className="th text-right">Revenue exposed</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((s) => {
                const late = (s.on_time_pct ?? 100) < LATE_THRESHOLD;
                return (
                  <tr key={s.supplier_id} className="hover:bg-surface2/70 transition-colors">
                    <td className="td font-display font-bold text-[14px]">{s.supplier_name}</td>
                    <td className="td">
                      <div className="flex items-center gap-3">
                        <div className="h-[6px] flex-1 min-w-[80px] rounded-full bg-surface2
                                        overflow-hidden">
                          <div className={`h-full rounded-full ${late ? "bg-bad" : "bg-good"}`}
                               style={{ width: `${s.on_time_pct ?? 0}%` }} />
                        </div>
                        <span className={`font-mono text-[13px] font-semibold tabular-nums
                                          w-[52px] text-right ${late ? "text-bad" : "text-good"}`}>
                          {s.on_time_pct}%
                        </span>
                      </div>
                    </td>
                    <td className="td text-right font-mono text-[13px] tabular-nums">
                      {s.lines_90d}
                    </td>
                    <td className="td text-right font-mono text-[13px] tabular-nums">
                      {s.customers_served}
                    </td>
                    <td className="td text-right font-mono text-[13px] font-semibold tabular-nums">
                      {eur(s.revenue_at_risk_eur)}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      <p className="text-[12px] text-ink3 mt-4">
        Revenue exposed is the at-risk revenue of every customer this supplier ships to — the same
        euro can appear under two suppliers.
      </p>
    </>
  );
}
