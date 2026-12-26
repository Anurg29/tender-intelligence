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
    "bg-gradient-to-b from-[#17a38f] via-[#0a7a6b] to-[#06584d] text-white border border-transparent shadow-[0_0_0_3px_rgba(10,110,98,0.10),0_6px_18px_rgba(10,110,98,0.28),inset_0_1px_6px_rgba(255,255,255,0.24)] hover:-translate-y-0.5 hover:shadow-[0_0_0_5px_rgba(10,110,98,0.16),0_10px_24px_rgba(10,110,98,0.34)] active:scale-[0.97]",
  secondary:
    "bg-white text-[#08242b] border border-[#cde0dc] shadow-[0_1px_3px_rgba(8,36,43,0.06)] hover:bg-[#edf5f3] hover:-translate-y-0.5 active:scale-[0.97]",
  accent:
    "bg-gradient-to-b from-[#fbbf24] via-[#f59e0b] to-[#d97706] text-white border border-transparent shadow-[0_0_0_3px_rgba(245,158,11,0.14),0_6px_18px_rgba(217,119,6,0.32),inset_0_1px_6px_rgba(255,255,255,0.28)] hover:-translate-y-0.5 hover:shadow-[0_0_0_5px_rgba(245,158,11,0.20),0_10px_24px_rgba(217,119,6,0.38)] active:scale-[0.97]",
  danger:
    "bg-gradient-to-b from-[#fb7185] via-[#e11d48] to-[#be123c] text-white border border-transparent shadow-[0_0_0_3px_rgba(225,29,72,0.12),0_6px_16px_rgba(225,29,72,0.28)] hover:-translate-y-0.5 active:scale-[0.97]",
  ghost:
    "bg-transparent text-[#0a6e62] border border-transparent hover:bg-[#e6f4f0] active:scale-[0.97]",
};

const sizeClasses: Record<ButtonSize, string> = {
  sm: "px-3.5 py-1.5 text-[12.5px] rounded-full gap-1.5",
  md: "px-4.5 py-2.5 text-[13.5px] rounded-full gap-2",
  lg: "px-6 py-3 text-[14.5px] rounded-full gap-2",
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
  const spinnerColor = variant === "secondary" || variant === "ghost" ? "#0a6e62" : "#ffffff";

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
      className={`inline-flex items-center justify-center font-semibold whitespace-nowrap transition-all duration-200 disabled:opacity-55 disabled:cursor-not-allowed ${variantClasses[variant]} ${sizeClasses[size]} ${className}`}
      {...rest}
    >
      {loading ? <Spinner color={spinnerColor} scale={spinnerScale} /> : leftIcon}
      <span>{children}</span>
      {!loading && rightIcon}
    </button>
  );
}
