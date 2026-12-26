"use client";

export default function TendersError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  return (
    <div className="card" style={{ display: "grid", gap: 12 }}>
      <h2 style={{ margin: 0, color: "#991b1b" }}>Something went wrong loading Tenders</h2>
      <p style={{ margin: 0, fontSize: 13.5, color: "#5c7076" }}>{error.message}</p>
      <div>
        <button type="button" className="btn btn-primary" onClick={reset}>
          Try Again
        </button>
      </div>
    </div>
  );
}
