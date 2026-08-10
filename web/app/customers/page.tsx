import { getCustomers, getCustomerSummary, type RiskBand } from "@/lib/api";
import { RiskTable } from "@/components/ui";
import { PageHeader } from "@/components/page-header";
import {
  BandFilter, CustomerSearch, Pagination, customersHref,
} from "@/components/customer-filters";
import { ScoreMethod } from "@/components/score-method";

export const dynamic = "force-dynamic";

const PAGE_SIZE = 50;
const BANDS: RiskBand[] = ["Critical", "High", "Watch", "Low"];

type SearchParams = Record<string, string | string[] | undefined>;

/** searchParams values are string | string[] | undefined - take the first only. */
function one(value: string | string[] | undefined): string {
  if (Array.isArray(value)) return value[0] ?? "";
  return value ?? "";
}

function parseBand(value: string | string[] | undefined): RiskBand | null {
  const raw = one(value);
  return BANDS.includes(raw as RiskBand) ? (raw as RiskBand) : null;
}

function parsePage(value: string | string[] | undefined): number {
  const n = Number.parseInt(one(value), 10);
  return Number.isFinite(n) && n > 0 ? n : 1;
}

export default async function Customers({ searchParams }: { searchParams: SearchParams }) {
  const band = parseBand(searchParams.band);
  const search = one(searchParams.q).trim();
  const requestedPage = parsePage(searchParams.page);

  // The chip counts come from the whole run, not from the page being shown -
  // that is the difference between "13,533 Critical" and "the 50 rows I fetched".
  const summary = await getCustomerSummary(search);
  const matching = band
    ? summary.bands.find((b) => b.risk_band === band)?.customers ?? 0
    : summary.total;

  // A deep link can outlive the rows it pointed at - clamp rather than 404.
  const lastPage = Math.max(1, Math.ceil(matching / PAGE_SIZE));
  const page = Math.min(requestedPage, lastPage);

  const rows = await getCustomers({
    band,
    search: search || null,
    limit: PAGE_SIZE,
    offset: (page - 1) * PAGE_SIZE,
  });

  return (
    <>
      <PageHeader
        eyebrow="Who might leave"
        title="Every customer, scored"
        aside={
          <span className="font-mono text-[12px] text-ink3">
            {summary.total} scored · highest risk first
          </span>
        }
      >
        The percentage is how likely each customer is to stop buying over the next 90 days.
        Filter by band, search by name, and page through the whole book.
      </PageHeader>

      <ScoreMethod bands={summary.bands} total={summary.total} />

      <div className="flex flex-wrap items-center justify-between gap-4 mt-6 mb-5">
        <BandFilter bands={summary.bands} active={band} search={search} total={summary.total} />
        <CustomerSearch band={band} search={search} />
      </div>

      <RiskTable rows={rows} filtered={band !== null || search !== ""} />

      <Pagination page={page} pageSize={PAGE_SIZE} total={matching} unit="customers"
                  hrefFor={(p) => customersHref({ band, search, page: p })} />
    </>
  );
}
