import { Spinner } from "@/components/ui/Spinner";

export default function TendersLoading() {
  return (
    <div style={{ display: "grid", gap: 18 }}>
      <div
        className="card"
        style={{
          minHeight: 160,
          display: "grid",
          placeItems: "center",
          gap: 12,
          background: "#f8fbfa",
        }}
      >
        <div style={{ display: "grid", justifyItems: "center", gap: 10 }}>
          <Spinner color="#2563eb" scale={1.35} label="Loading tenders..." />
          <span style={{ fontSize: 13.5, fontWeight: 600, color: "#475569" }}>
            Loading workspace...
          </span>
        </div>
      </div>
      <div className="kpi-grid">
        {[1, 2, 3, 4].map((n) => (
          <div key={n} className="kpi-card" style={{ height: 82, background: "#f0f6f5" }} />
        ))}
      </div>
    </div>
  );
}
