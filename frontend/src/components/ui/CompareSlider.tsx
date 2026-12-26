"use client";

import { useCallback, useRef, useState, type ReactNode } from "react";
import { ChevronsLeftRight } from "lucide-react";

export interface CompareSliderProps {
  first: ReactNode;
  second: ReactNode;
  firstLabel?: string;
  secondLabel?: string;
  initialPosition?: number;
  minHeight?: number;
}

export function CompareSlider({
  first,
  second,
  firstLabel = "Tender A",
  secondLabel = "Tender B",
  initialPosition = 50,
  minHeight = 360,
}: CompareSliderProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const draggingRef = useRef(false);
  const [pos, setPos] = useState(() => Math.min(96, Math.max(4, initialPosition)));

  const updateFromClientX = useCallback((clientX: number) => {
    const el = containerRef.current;
    if (!el) return;
    const rect = el.getBoundingClientRect();
    if (rect.width <= 0) return;
    const pct = ((clientX - rect.left) / rect.width) * 100;
    setPos(Math.min(96, Math.max(4, pct)));
  }, []);

  return (
    <div style={{ display: "grid", gap: 8 }}>
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          fontSize: 12,
          fontWeight: 600,
          color: "#4b6369",
          padding: "0 4px",
        }}
      >
        <span>{firstLabel}</span>
        <span style={{ color: "#08695c" }}>Drag slider or use arrow keys ({Math.round(pos)}%)</span>
        <span>{secondLabel}</span>
      </div>

      <div
        ref={containerRef}
        role="slider"
        tabIndex={0}
        aria-label="Compare tenders slider"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={Math.round(pos)}
        onKeyDown={(e) => {
          if (e.key === "ArrowLeft") setPos((p) => Math.max(4, p - 4));
          if (e.key === "ArrowRight") setPos((p) => Math.min(96, p + 4));
        }}
        onPointerDown={(e) => {
          draggingRef.current = true;
          e.currentTarget.setPointerCapture(e.pointerId);
          updateFromClientX(e.clientX);
        }}
        onPointerMove={(e) => {
          if (!draggingRef.current) return;
          updateFromClientX(e.clientX);
        }}
        onPointerUp={() => {
          draggingRef.current = false;
        }}
        onPointerCancel={() => {
          draggingRef.current = false;
        }}
        style={{
          position: "relative",
          minHeight,
          borderRadius: 18,
          overflow: "hidden",
          border: "1px solid #d2e2df",
          background: "#08242b",
          userSelect: "none",
          touchAction: "none",
          cursor: "ew-resize",
          boxShadow: "0 14px 36px rgba(8, 36, 43, 0.1)",
        }}
      >
        {/* Base layer: Tender B (dark surface) */}
        <div
          style={{
            position: "absolute",
            inset: 0,
            background: "linear-gradient(145deg, #08242b 0%, #0d3a42 100%)",
            color: "#ffffff",
            overflow: "auto",
          }}
        >
          {second}
        </div>

        {/* Clipped overlay layer: Tender A (light surface) */}
        <div
          style={{
            position: "absolute",
            inset: 0,
            background: "#ffffff",
            color: "#08242b",
            clipPath: `inset(0 ${100 - pos}% 0 0)`,
            overflow: "auto",
          }}
        >
          {first}
        </div>

        {/* Draggable divider */}
        <div
          aria-hidden="true"
          style={{
            position: "absolute",
            top: 0,
            bottom: 0,
            left: `${pos}%`,
            width: 3,
            transform: "translateX(-50%)",
            background: "linear-gradient(180deg, #5ec7b2 0%, #0a6e62 50%, #5ec7b2 100%)",
            boxShadow: "0 0 18px rgba(94, 199, 178, 0.65)",
            pointerEvents: "none",
            zIndex: 10,
          }}
        >
          <div
            style={{
              position: "absolute",
              top: "50%",
              left: "50%",
              transform: "translate(-50%, -50%)",
              width: 38,
              height: 38,
              borderRadius: "999px",
              background: "#ffffff",
              color: "#08695c",
              border: "2px solid #0a6e62",
              display: "grid",
              placeItems: "center",
              boxShadow: "0 6px 20px rgba(8, 36, 43, 0.28)",
            }}
          >
            <ChevronsLeftRight size={17} />
          </div>
        </div>
      </div>
    </div>
  );
}
