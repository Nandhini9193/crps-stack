export function PageHeader({ eyebrow, title, children, aside }: {
  eyebrow: string;
  title: string;
  children?: React.ReactNode;
  aside?: React.ReactNode;
}) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-6 pb-8">
      <div>
        <div className="flex items-center gap-2.5">
          <span className="w-6 h-px bg-accent" aria-hidden />
          <span className="eyebrow">{eyebrow}</span>
        </div>
        <h1 className="text-[34px] font-extrabold mt-3.5 leading-[1.1]">{title}</h1>
        {children && (
          <p className="text-ink2 text-[15.5px] mt-3 max-w-[62ch]">{children}</p>
        )}
      </div>
      {aside}
    </div>
  );
}

/** The framed explainer strip from the design — one sentence on what this screen is. */
export function Callout({ title, children, icon: Icon }: {
  title: string;
  children: React.ReactNode;
  icon?: (p: { className?: string }) => JSX.Element;
}) {
  return (
    <div className="flex gap-4 p-4 pl-5 rounded-card bg-surface border border-line shadow-sm
                    border-l-[3px] border-l-accent">
      {Icon && (
        <span className="w-9 h-9 shrink-0 rounded-[10px] grid place-items-center
                         bg-accentBg text-accent">
          <Icon />
        </span>
      )}
      <div className="min-w-0">
        <div className="font-display font-extrabold text-[14.5px]">{title}</div>
        <p className="text-ink2 text-[13.5px] mt-1 leading-relaxed">{children}</p>
      </div>
    </div>
  );
}
