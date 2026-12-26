import type { ReactNode } from "react";

interface PageHeaderProps {
  title: string;
  subtitle: string;
  icon?: ReactNode;
  statusBadge?: ReactNode;
  actions?: ReactNode;
}

export function PageHeader({ title, subtitle, icon, statusBadge, actions }: PageHeaderProps) {
  return (
    <div className="page-header-row">
      <div style={{ display: "flex", alignItems: "flex-start", gap: 12 }}>
        {icon && (
          <div
            style={{
              width: 42,
              height: 42,
              borderRadius: 12,
              background: "#e6f4f0",
              color: "#08695c",
              display: "grid",
              placeItems: "center",
              flexShrink: 0,
              marginTop: 2,
            }}
          >
            {icon}
          </div>
        )}
        <div>
          <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
            <h1 style={{ margin: 0, fontSize: 23, color: "#08242b", letterSpacing: "-0.015em" }}>
              {title}
            </h1>
            {statusBadge}
          </div>
          <p style={{ margin: "4px 0 0", fontSize: 13.5, color: "#5c7076" }}>{subtitle}</p>
        </div>
      </div>
      {actions && (
        <div style={{ display: "flex", gap: 10, flexWrap: "wrap", alignItems: "center" }}>
          {actions}
        </div>
      )}
    </div>
  );
}
