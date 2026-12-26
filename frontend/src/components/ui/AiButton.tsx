/*
 * From Uiverse.io by prikshit_1236 - https://uiverse.io/prikshit_1236/loud-fly-32
 * MIT License, Copyright (c) prikshit_1236 (X man)
 */
import type { ButtonHTMLAttributes, ReactNode } from "react";
import { Spinner } from "./Spinner";

export type AiButtonTone = "violet" | "teal";
export type AiButtonSize = "sm" | "md" | "lg";

export interface AiButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  tone?: AiButtonTone;
  size?: AiButtonSize;
  loading?: boolean;
  sparkle?: boolean;
  children: ReactNode;
}

export function AiButton({
  tone = "violet",
  size = "md",
  loading = false,
  sparkle = true,
  disabled,
  className = "",
  children,
  ...rest
}: AiButtonProps) {
  const toneClass = tone === "teal" ? "ti-ai-button--teal" : "";
  const sizeClass = `ti-ai-button--${size}`;
  const spinnerScale = size === "sm" ? 0.36 : size === "lg" ? 0.5 : 0.42;

  return (
    <button
      disabled={disabled || loading}
      className={`ti-ai-button ${toneClass} ${sizeClass} ${className}`}
      {...rest}
    >
      <span>{children}</span>
      {loading ? (
        <Spinner color="#ffffff" scale={spinnerScale} label="Working..." />
      ) : (
        sparkle && <span className="ti-ai-sparkle" aria-hidden="true">✦</span>
      )}
    </button>
  );
}
