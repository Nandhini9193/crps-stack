import Link from "next/link";
import { eur, pct, type Driver, type RiskBand } from "@/lib/api";
import { IconArrowRight } from "./icons";

const BAND: Record<RiskBand, { chip: string; bar: string; text: string }> = {
  Low:      { chip: "bg-goodBg text-good",   bar: "bg-good",  text: "text-good" },
  Watch:    { chip: "bg-warnBg text-warn",   bar: "bg-warn",  text: "text-warn" },
  High:     { chip: "bg-alertBg text-alert", bar: "bg-alert", text: "text-alert" },
  Critical: { chip: "bg-badBg text-bad",     bar: "bg-bad",   text: "text-bad" },
};

const band = (b: RiskBand) => BAND[b] ?? BAND.Low;

export function RiskBadge({ band: b }: { band: RiskBand }) {
  return (
    <span className={`inline-flex items-center rounded-full px-2.5 py-0.5 font-mono
                      text-[10px] uppercase tracking-[0.06em] font-semibold ${band(b).chip}`}>
      {b}
    </span>
  );
}

/** Probability as a filled track, coloured by the band it falls in. */
export function RiskBar({ prob, band: b, className = "" }: {
  prob: number; band: RiskBand; className?: string;
}) {
  return (
    <div className={`flex items-center gap-3 ${className}`}>
      <div className="h-[6px] flex-1 min-w-[64px] rounded-full bg-surface2 overflow-hidden">
        <div className={`h-full rounded-full ${band(b).bar}`}
             style={{ width: `${Math.max(2, Math.min(100, prob * 100))}%` }} />
      </div>
      <span className={`font-mono text-[13px] font-semibold tabular-nums w-[42px] text-right
                        ${band(b).text}`}>
        {pct(prob)}
      </span>
    </div>
  );
}

/**
 * Headline number. `note` is the small figure top-right; keep it to something
 * derived from the same scoring run rather than an invented comparison.
 */
export function Kpi({ label, value, note, hint, icon: Icon, tone = "accent" }: {
  label: string;
  value: string;
  note?: string;
  hint?: string;
  icon?: (p: { className?: string }) => JSX.Element;
  tone?: "accent" | "bad" | "alert" | "warn" | "teal";
}) {
  const tones = {
    accent: "bg-accentBg text-accent",
    bad: "bg-badBg text-bad",
    alert: "bg-alertBg text-alert",
    warn: "bg-warnBg text-warn",
    teal: "bg-tealBg text-teal",
  } as const;

  return (
    <div className="card p-5 flex flex-col">
      <div className="flex items-start justify-between gap-3 min-h-[36px]">
        {Icon && (
          <span className={`w-9 h-9 rounded-[10px] grid place-items-center ${tones[tone]}`}>
            <Icon />
          </span>
        )}
        {note && (
          <span className="font-mono text-[11px] text-ink3 pt-1.5 text-right">{note}</span>
        )}
      </div>
      <div className="stat-label mt-4">{label}</div>
      <div className="font-display text-[30px] font-extrabold mt-1.5 leading-none tabular-nums">
        {value}
      </div>
      {hint && (
        <p className="text-[12.5px] text-ink2 mt-auto pt-3 border-t border-line leading-snug
                      first-letter:uppercase">
          {hint}
        </p>
      )}
    </div>
  );
}

/**
 * The four driver groups, as a share of what is pushing this customer's risk
 * up. An empty list is a real answer, not missing data: every group's net
 * contribution was zero or negative, so nothing is pushing the score up.
 */
export function DriverBars({ drivers }: { drivers: Driver[] }) {
  if (!drivers.length) {
    return (
      <p className="text-ink2 text-sm">
        Nothing is pushing this customer&rsquo;s risk up — every signal reads at or below
        the book average.
      </p>
    );
  }
  return (
    <div className="space-y-3.5">
      {drivers.map((d) => (
        <div key={d.rank}>
          <div className="flex justify-between text-[13px] mb-1.5">
            <span className="text-ink2">{d.driver}</span>
            <span className="font-mono text-ink3 tabular-nums">{d.contribution_pct}%</span>
          </div>
          <div className="h-2 rounded-full bg-surface2 overflow-hidden">
            <div className="h-full rounded-full bg-accent"
                 style={{ width: `${Math.min(100, d.contribution_pct)}%` }} />
          </div>
        </div>
      ))}
    </div>
  );
}

type Row = {
  customer_id: string; customer_name: string; company: string | null;
  annual_revenue_eur: number | null; days_since_last_order: number | null;
  churn_prob: number; risk_band: RiskBand; revenue_at_risk_eur: number | null;
};

export function EmptyState({ title, body }: { title: string; body: React.ReactNode }) {
  return (
    <div className="card p-10 text-center">
      <p className="font-display font-extrabold text-[16px]">{title}</p>
      <p className="text-ink2 text-sm mt-1.5">{body}</p>
    </div>
  );
}

export function RiskTable({ rows, filtered = false }: { rows: Row[]; filtered?: boolean }) {
  if (!rows.length) {
    // An empty table means two very different things: nothing scored at all, or
    // a filter that matches nobody. Only the first one is an operator problem.
    return filtered ? (
      <EmptyState
        title="No customers match these filters"
        body="Clear the search, or pick a different risk band."
      />
    ) : (
      <EmptyState
        title="No customers scored yet"
        body={
          <>Run <code className="font-mono">ml/score_bridge.py</code> to populate the
          dashboard.</>
        }
      />
    );
  }
  return (
    <div className="panel">
      <div className="overflow-x-auto">
        <table className="w-full border-collapse min-w-[880px]">
          <thead>
            <tr>
              <th className="th">Customer</th>
              <th className="th">Type</th>
              <th className="th text-right">Yearly value</th>
              <th className="th text-right">Days quiet</th>
              <th className="th w-[190px]">Risk of leaving</th>
              <th className="th">Status</th>
              <th className="th text-right">Money at risk</th>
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
                <td className="td text-right font-mono text-[13px] tabular-nums">
                  {r.days_since_last_order ?? "—"}
                </td>
                <td className="td"><RiskBar prob={r.churn_prob} band={r.risk_band} /></td>
                <td className="td"><RiskBadge band={r.risk_band} /></td>
                <td className="td text-right font-mono text-[13px] font-semibold tabular-nums">
                  {eur(r.revenue_at_risk_eur)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

/** Compact version of the risk table for the dashboard's left column. */
export function AttentionList({ rows }: { rows: Row[] }) {
  if (!rows.length) {
    return (
      <p className="px-5 py-12 text-center text-ink2 text-sm">
        No customer is scored High or Critical.
      </p>
    );
  }
  return (
    <ul>
      {rows.map((r) => (
        <li key={r.customer_id}
            className="px-5 py-4 border-b border-line last:border-b-0 hover:bg-surface2/70
                       transition-colors">
          <div className="flex items-center gap-4">
            <div className="min-w-0 flex-1">
              <div className="flex items-center gap-2.5">
                <Link href={`/customers/${r.customer_id}`}
                      className="font-display font-extrabold text-[14.5px] truncate
                                 hover:text-accentInk">
                  {r.customer_name}
                </Link>
                <RiskBadge band={r.risk_band} />
              </div>
              <div className="font-mono text-[11.5px] text-ink3 mt-1">
                {r.company ?? "—"} · {eur(r.revenue_at_risk_eur)} at risk
              </div>
            </div>
            <RiskBar prob={r.churn_prob} band={r.risk_band} className="w-[150px] shrink-0" />
          </div>
        </li>
      ))}
    </ul>
  );
}

/**
 * How the scored book splits across the four bands. This fills the slot the
 * mockup gave an eight-week trend chart: the database holds a single scoring
 * run, so there is no history to plot yet.
 */
export function BandMix({ bands, total }: {
  bands: Array<{ band: RiskBand; count: number; revenue: number }>;
  total: number;
}) {
  const share = (n: number) => (n / Math.max(1, total)) * 100;
  return (
    <div className="p-5">
      <div className="flex h-2.5 rounded-full overflow-hidden bg-surface2 gap-0.5">
        {bands.filter((b) => b.count > 0).map((b) => (
          <div key={b.band} className={band(b.band).bar}
               style={{ width: `${share(b.count)}%` }}
               title={`${b.band}: ${b.count}`} />
        ))}
      </div>
      <ul className="mt-5 space-y-3.5">
        {bands.map((b) => (
          <li key={b.band} className="flex items-center gap-3 text-[13px]">
            <span className={`w-2.5 h-2.5 rounded-full shrink-0 ${band(b.band).bar}`} />
            <span className="font-display font-bold">{b.band}</span>
            <span className="text-ink3 font-mono text-[11.5px]">{share(b.count).toFixed(0)}%</span>
            <span className="ml-auto font-mono tabular-nums text-ink2">{b.count}</span>
            <span className="font-mono tabular-nums w-[96px] text-right font-semibold">
              {eur(b.revenue)}
            </span>
          </li>
        ))}
      </ul>
      <p className="text-[12px] text-ink3 mt-5 pt-4 border-t border-line leading-snug">
        All {total} scored customers, split by band. The right-hand column is the revenue
        each band puts at risk.
      </p>
    </div>
  );
}

export function MoreLink({ href, children }: { href: string; children: React.ReactNode }) {
  return (
    <Link href={href} className="link-quiet">
      {children}
      <IconArrowRight className="w-4 h-4" />
    </Link>
  );
}
