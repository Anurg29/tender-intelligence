/*
 * From Uiverse.io by PriyanshuGupta28 - https://uiverse.io/PriyanshuGupta28/calm-earwig-94
 * MIT License, Copyright (c) PriyanshuGupta28 (Priyanshu Gupta)
 */
import type { CSSProperties } from "react";

export interface SpinnerProps {
  color?: string;
  scale?: number;
  label?: string;
  className?: string;
}

export function Spinner({
  color = "#08242b",
  scale = 1,
  label = "Loading...",
  className = "",
}: SpinnerProps) {
  const boxSize = Math.round(36 * scale);
  const style: CSSProperties & { "--ti-spinner-color"?: string } = {
    transform: `scale(${scale})`,
    "--ti-spinner-color": color,
  };

  return (
    <span
      role="status"
      aria-label={label}
      className={`ti-uiverse-spinner-wrap ${className}`}
      style={{ width: boxSize, height: boxSize }}
    >
      <span className="ti-uiverse-spinner" style={style}>
        <div />
        <div />
        <div />
        <div />
        <div />
        <div />
        <div />
        <div />
        <div />
        <div />
      </span>
    </span>
  );
}
