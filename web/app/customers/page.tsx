import { getCustomers } from "@/lib/api";
import { RiskTable } from "@/components/ui";
import { PageHeader } from "@/components/page-header";

export const dynamic = "force-dynamic";

export default async function Customers() {
  const rows = await getCustomers("?limit=100");
  return (
    <>
      <PageHeader
        eyebrow="Who might leave"
        title="Every customer, scored"
        aside={
          <span className="font-mono text-[12px] text-ink3">
            {rows.length} accounts · highest risk first
          </span>
        }
      >
        The percentage is how likely each customer is to stop buying over the next 90 days.
      </PageHeader>
      <RiskTable rows={rows} />
    </>
  );
}
