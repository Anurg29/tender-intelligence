import type { ReactNode } from "react";

export interface EmptyStateProps {
  icon?: ReactNode;
  title: string;
  description: string;
  action?: ReactNode;
}

export function EmptyState({ icon, title, description, action }: EmptyStateProps) {
  return (
    <div
      style={{
        display: "grid",
        justifyItems: "center",
        textAlign: "center",
        gap: 10,
        padding: "36px 24px",
        borderRadius: 14,
        border: "1px dashed #c7dbd7",
        background: "#f8fbfa",
      }}
    >
      {icon && (
        <div
          style={{
            width: 48,
            height: 48,
            borderRadius: 14,
            background: "#e6f4f0",
            color: "#0a6e62",
            display: "grid",
            placeItems: "center",
          }}
        >
          {icon}
        </div>
      )}
      <strong style={{ fontSize: 15, color: "#08242b" }}>{title}</strong>
      <p style={{ margin: 0, maxWidth: 420, fontSize: 13.5, color: "#5c7076" }}>{description}</p>
      {action && <div style={{ marginTop: 4 }}>{action}</div>}
    </div>
  );
}
