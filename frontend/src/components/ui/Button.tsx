import type { ButtonHTMLAttributes, ReactNode } from "react";
import { Spinner } from "./Spinner";

export type ButtonVariant = "primary" | "secondary" | "accent" | "danger" | "ghost" | "ai";
export type ButtonSize = "sm" | "md" | "lg";

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: ButtonSize;
  loading?: boolean;
  leftIcon?: ReactNode;
  rightIcon?: ReactNode;
}

const variantClasses: Record<Exclude<ButtonVariant, "ai">, string> = {
  primary:
    "bg-[#2563eb] text-white border border-[#1d4ed8] shadow-[0_1px_2px_rgba(15,23,42,0.08)] hover:bg-[#1d4ed8] active:scale-[0.98]",
  secondary:
    "bg-white text-[#0f172a] border border-[#e2e8f0] shadow-[0_1px_2px_rgba(15,23,42,0.04)] hover:bg-[#f1f5f9] hover:border-[#cbd5e1] active:scale-[0.98]",
  accent:
    "bg-[#0f172a] text-white border border-[#0f172a] shadow-[0_1px_2px_rgba(15,23,42,0.12)] hover:bg-[#1e293b] active:scale-[0.98]",
  danger:
    "bg-[#e11d48] text-white border border-[#be123c] shadow-[0_1px_2px_rgba(225,29,72,0.18)] hover:bg-[#be123c] active:scale-[0.98]",
  ghost:
    "bg-transparent text-[#334155] border border-transparent hover:bg-[#f1f5f9] hover:text-[#0f172a] active:scale-[0.98]",
};

const sizeClasses: Record<ButtonSize, string> = {
  sm: "px-3 py-1.5 text-[12.5px] rounded-lg gap-1.5",
  md: "px-4 py-2 text-[13.5px] rounded-lg gap-2",
  lg: "px-5 py-2.5 text-[14.5px] rounded-lg gap-2",
};

export function Button({
  variant = "primary",
  size = "md",
  loading = false,
  leftIcon,
  rightIcon,
  disabled,
  className = "",
  children,
  ...rest
}: ButtonProps) {
  const spinnerScale = size === "sm" ? 0.36 : size === "lg" ? 0.48 : 0.42;
  const spinnerColor = variant === "secondary" || variant === "ghost" ? "#2563eb" : "#ffffff";

  if (variant === "ai") {
    return (
      <button
        disabled={disabled || loading}
        className={`ti-ai-button ti-ai-button--${size} ${className}`}
        {...rest}
      >
        {loading ? <Spinner color="#ffffff" scale={spinnerScale} /> : leftIcon}
        <span>{children}</span>
        {!loading && (rightIcon ?? <span className="ti-ai-sparkle" aria-hidden="true">✦</span>)}
      </button>
    );
  }

  return (
    <button
      disabled={disabled || loading}
      className={`inline-flex items-center justify-center font-semibold whitespace-nowrap transition-all duration-150 disabled:opacity-55 disabled:cursor-not-allowed ${variantClasses[variant]} ${sizeClasses[size]} ${className}`}
      {...rest}
    >
      {loading ? <Spinner color={spinnerColor} scale={spinnerScale} /> : leftIcon}
      <span>{children}</span>
      {!loading && rightIcon}
    </button>
  );
}
