import { getHealth, getKpis } from "@/lib/api";

/**
 * Thin status strip. Reads the same active run the pages below it read, so an
 * amber dot here means the numbers on the page are stale or missing.
 */
export async function TopBar() {
  let run: number | null = null;
  let version: string | null = null;
  let scoredAt: string | null = null;
  let online = false;

  try {
    const [health, kpis] = await Promise.all([getHealth(), getKpis()]);
    online = health.database === "up";
    run = health.active_run;
    version = kpis.model_version;
    scoredAt = kpis.scored_at;
  } catch {
    online = false;
  }

  const ok = online && run != null;

  return (
    <header className="sticky top-0 z-30 h-[72px] shrink-0 flex items-center gap-4 px-6 lg:px-10
                       border-b border-line bg-canvas/95 backdrop-blur-md">
      <div className="hidden sm:flex items-center gap-2 font-mono text-[11.5px] text-ink3">
        <span className="uppercase tracking-[0.12em]">Scored</span>
        <span className="text-ink2">{scoredAt ?? "—"}</span>
      </div>

      <div className="ml-auto flex items-center gap-2.5">
        {version && (
          <span className="hidden md:inline-flex items-center gap-2 h-9 px-3 rounded-ctl
                           border border-line bg-surface font-mono text-[11.5px] text-ink2">
            <span className="text-ink3">model</span>
            {version}
          </span>
        )}
        <span className={`inline-flex items-center gap-2 h-9 px-3.5 rounded-ctl border
                          font-display font-bold text-[12.5px]
                          ${ok ? "border-line bg-surface text-ink2"
                               : "border-alert/30 bg-alertBg text-alert"}`}>
          <span className={`w-2 h-2 rounded-full ${ok ? "bg-good" : "bg-alert"}`} />
          {ok ? `Live · run ${run}` : "No active run"}
        </span>
      </div>
    </header>
  );
}
