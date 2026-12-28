export interface ProgressBarProps {
  value: number;
  label?: string;
  showPercent?: boolean;
  height?: number;
}

export function ProgressBar({
  value,
  label,
  showPercent = true,
  height = 8,
}: ProgressBarProps) {
  const clamped = Math.max(0, Math.min(100, Math.round(value)));
  return (
    <div>
      {(label || showPercent) && (
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            fontSize: 12,
            color: "#475569",
            marginBottom: 5,
          }}
        >
          <span>{label}</span>
          {showPercent && <strong style={{ color: "#2563eb" }}>{clamped}%</strong>}
        </div>
      )}
      <div
        style={{
          height,
          borderRadius: 999,
          background: "#e7efed",
          overflow: "hidden",
        }}
      >
        <div
          style={{
            width: `${clamped}%`,
            height: "100%",
            borderRadius: 999,
            background: "linear-gradient(90deg, #2563eb, #10b981, #f59e0b)",
            transition: "width 250ms ease",
          }}
        />
      </div>
    </div>
  );
}
