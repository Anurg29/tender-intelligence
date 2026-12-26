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
            color: "#4b6369",
            marginBottom: 5,
          }}
        >
          <span>{label}</span>
          {showPercent && <strong style={{ color: "#08695c" }}>{clamped}%</strong>}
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
            background: "linear-gradient(90deg, #0a6e62, #10b981, #f59e0b)",
            transition: "width 250ms ease",
          }}
        />
      </div>
    </div>
  );
}
