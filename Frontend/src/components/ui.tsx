import type { ReactNode } from "react";

export function Card({
  children,
  className = "",
  padding = "p-5",
}: {
  children: ReactNode;
  className?: string;
  padding?: string;
}) {
  return (
    <div
      className={`bg-surface rounded-[16px] border border-line shadow-1 ${padding} ${className}`}
    >
      {children}
    </div>
  );
}

type ButtonVariant = "primary" | "secondary" | "ink";

export function Button({
  children,
  variant = "primary",
  icon,
  onClick,
  className = "",
  disabled = false,
  type = "button",
}: {
  children?: ReactNode;
  variant?: ButtonVariant;
  icon?: ReactNode;
  onClick?: () => void;
  className?: string;
  disabled?: boolean;
  type?: "button" | "submit";
}) {
  const variants: Record<ButtonVariant, string> = {
    primary: "bg-brand text-white hover:bg-brand-500 disabled:opacity-40",
    secondary:
      "bg-surface text-fg-1 border border-line-2 hover:bg-surface-2 disabled:opacity-40",
    ink: "bg-ink text-white hover:bg-ink-2 disabled:opacity-40",
  };
  return (
    <button
      type={type}
      onClick={onClick}
      disabled={disabled}
      className={`inline-flex items-center justify-center gap-2 px-4 h-10 rounded-md font-semibold text-sm font-sans transition-colors duration-150 ease-out-soft ${variants[variant]} ${className}`}
    >
      {icon}
      {children}
    </button>
  );
}

export function IconButton({
  icon,
  onClick,
  className = "",
  ariaLabel,
}: {
  icon: ReactNode;
  onClick?: () => void;
  className?: string;
  ariaLabel?: string;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-label={ariaLabel}
      className={`inline-flex items-center justify-center w-10 h-10 rounded-md border border-line bg-surface hover:bg-surface-2 text-fg-2 transition-colors duration-150 ${className}`}
    >
      {icon}
    </button>
  );
}

export function Amount({
  value,
  size = "md",
  color,
  prefix = "S/",
  className = "",
}: {
  value: string | number;
  size?: "sm" | "md" | "lg" | "xl" | "hero";
  color?: string;
  prefix?: string | null;
  className?: string;
}) {
  const sizeClass = {
    sm: "text-sm",
    md: "text-lg",
    lg: "text-2xl",
    xl: "text-[38px]",
    hero: "text-[56px]",
  }[size];
  const n = typeof value === "string" ? Number(value) : value;
  const formatted = Number.isNaN(n)
    ? "0"
    : n.toLocaleString("en-US", { minimumFractionDigits: 0, maximumFractionDigits: 2 });
  return (
    <span
      className={`font-mono tabular font-semibold leading-tight tracking-tight ${sizeClass} ${className}`}
      style={color ? { color } : undefined}
    >
      {prefix && <span className="text-fg-3 font-medium mr-1">{prefix}</span>}
      {formatted}
    </span>
  );
}

export function Eyebrow({ children }: { children: ReactNode }) {
  return (
    <div className="text-xs font-bold text-fg-3 uppercase tracking-[0.06em]">
      {children}
    </div>
  );
}
