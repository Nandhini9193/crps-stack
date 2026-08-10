import Link from "next/link";
import type { BandCount, RiskBand } from "@/lib/api";

/**
 * Filter and pagination controls for the customer list.
 *
 * All of it is plain links and a GET form, so the whole screen stays a server
 * component and the filter state lives in the URL - shareable, bookmarkable,
 * and correct on a hard refresh.
 */

export type CustomerFilters = {
  band: RiskBand | null;
  search: string;
  page: number;
};

/** Builds a customers URL, omitting defaults so shared links stay readable. */
export function customersHref({ band, search, page }: Partial<CustomerFilters>) {
  const qs = new URLSearchParams();
  if (band) qs.set("band", band);
  if (search) qs.set("q", search);
  if (page && page > 1) qs.set("page", String(page));
  const s = qs.toString();
  return s ? `/customers?${s}` : "/customers";
}

const CHIP_TONE: Record<RiskBand, string> = {
  Low: "bg-goodBg text-good border-good/30",
  Watch: "bg-warnBg text-warn border-warn/30",
  High: "bg-alertBg text-alert border-alert/30",
  Critical: "bg-badBg text-bad border-bad/30",
};

const chipBase = `inline-flex items-center gap-2 rounded-full border px-3.5 py-1.5
                  text-[12.5px] font-display font-bold transition-colors`;

export function BandFilter({ bands, active, search, total }: {
  bands: BandCount[];
  active: RiskBand | null;
  search: string;
  total: number;
}) {
  return (
    <div className="flex flex-wrap items-center gap-2">
      <Link
        href={customersHref({ search })}
        className={`${chipBase} ${active === null
          ? "bg-accent text-white border-accent"
          : "bg-surface text-ink2 border-line hover:bg-surface2"}`}
      >
        All bands
        <span className="font-mono text-[11px] tabular-nums opacity-80">{total}</span>
      </Link>

      {bands.map((b) => {
        const on = active === b.risk_band;
        return (
          <Link
            key={b.risk_band}
            href={customersHref({ band: b.risk_band, search })}
            className={`${chipBase} ${on
              ? `${CHIP_TONE[b.risk_band]} ring-2 ring-offset-1 ring-current`
              : "bg-surface text-ink2 border-line hover:bg-surface2"}`}
          >
            {b.risk_band}
            <span className="font-mono text-[11px] tabular-nums opacity-80">
              {b.customers}
            </span>
          </Link>
        );
      })}
    </div>
  );
}

/**
 * A plain GET form - no client JS. The active band rides along in a hidden
 * field so searching does not silently drop the band you are filtered to, and
 * `page` is deliberately absent so a new search starts at page 1.
 */
export function CustomerSearch({ band, search }: { band: RiskBand | null; search: string }) {
  return (
    <form action="/customers" method="get" className="flex items-center gap-2">
      {band && <input type="hidden" name="band" value={band} />}
      <input
        type="search"
        name="q"
        defaultValue={search}
        placeholder="Search customer name…"
        aria-label="Search customer name"
        className="h-9 w-[240px] rounded-[10px] border border-line bg-surface px-3
                   text-[13px] placeholder:text-ink3 focus:outline-none
                   focus:ring-2 focus:ring-accent/40 focus:border-accent"
      />
      <button
        type="submit"
        className="h-9 rounded-[10px] bg-accent px-4 text-[13px] font-display font-bold
                   text-white hover:bg-accentInk transition-colors"
      >
        Search
      </button>
      {search && (
        <Link href={customersHref({ band })} className="link-quiet text-[12.5px]">
          Clear
        </Link>
      )}
    </form>
  );
}

const pageBtn = `inline-flex items-center justify-center h-9 min-w-[36px] rounded-[10px]
                 border border-line px-3 text-[13px] font-display font-bold transition-colors`;

/**
 * Shared by the customer and supplier tables. `hrefFor` keeps the URL shape the
 * caller's business - the customer list carries band and search, the supplier
 * list carries nothing.
 */
export function Pagination({ page, pageSize, total, hrefFor, unit = "rows" }: {
  page: number;
  pageSize: number;
  total: number;
  hrefFor: (page: number) => string;
  unit?: string;
}) {
  const lastPage = Math.max(1, Math.ceil(total / pageSize));
  const from = total === 0 ? 0 : (page - 1) * pageSize + 1;
  const to = Math.min(page * pageSize, total);

  return (
    <div className="flex flex-wrap items-center justify-between gap-4 mt-5">
      <p className="font-mono text-[12px] text-ink3 tabular-nums">
        Showing {from}–{to} of {total} {unit} · page {page} of {lastPage}
      </p>

      <div className="flex items-center gap-2">
        {page > 1 ? (
          <Link href={hrefFor(page - 1)}
                className={`${pageBtn} bg-surface hover:bg-surface2`}>
            ← Previous
          </Link>
        ) : (
          <span className={`${pageBtn} bg-surface2 text-ink3 cursor-not-allowed`}>
            ← Previous
          </span>
        )}

        {page < lastPage ? (
          <Link href={hrefFor(page + 1)}
                className={`${pageBtn} bg-surface hover:bg-surface2`}>
            Next →
          </Link>
        ) : (
          <span className={`${pageBtn} bg-surface2 text-ink3 cursor-not-allowed`}>
            Next →
          </span>
        )}
      </div>
    </div>
  );
}
