"use client";

/** Shown when the API is unreachable - tells the operator what to start. */
export default function Error({ error }: { error: Error }) {
  return (
    <div className="card p-8 mt-16">
      <h2 className="text-[20px] font-extrabold">The dashboard can&apos;t reach the API</h2>
      <p className="text-ink2 mt-2 text-sm">
        Start it with <code className="font-mono">uvicorn main:app --port 8000</code> from the
        <code className="font-mono"> api/</code> folder, then reload. If it is running, check that
        a scoring run is active: <code className="font-mono">GET /api/health</code>.
      </p>
      <pre className="mt-4 p-3 rounded-ctl bg-surface2 text-[12px] font-mono
                      text-ink2 overflow-x-auto">{error.message}</pre>
    </div>
  );
}
