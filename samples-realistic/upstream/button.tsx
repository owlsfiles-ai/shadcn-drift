// Realistic-size synthetic component written for this prototype.
// It mimics the copy-paste model (variants map + cn helper) but no line
// is copied from shadcn/ui or any other project.
import * as React from "react";
import { cn } from "@/lib/utils";

const baseClasses = [
  "inline-flex items-center justify-center gap-2 whitespace-nowrap",
  "rounded-md text-sm font-medium transition-colors",
  "outline-none focus-visible:ring-2 focus-visible:ring-zinc-950 focus-visible:ring-offset-2",
  "disabled:pointer-events-none disabled:opacity-50",
  "[&_svg]:pointer-events-none [&_svg]:size-4 [&_svg]:shrink-0",
].join(" ");

const variantClasses = {
  default: "bg-zinc-900 text-zinc-50 shadow hover:bg-zinc-900/90",
  destructive: "bg-red-600 text-zinc-50 shadow-sm hover:bg-red-600/90",
  outline:
    "border border-zinc-200 bg-white shadow-sm hover:bg-zinc-100 hover:text-zinc-900",
  secondary: "bg-zinc-100 text-zinc-900 shadow-sm hover:bg-zinc-100/80",
  ghost: "hover:bg-zinc-100 hover:text-zinc-900",
  link: "text-zinc-900 underline-offset-4 hover:underline",
};

const sizeClasses = {
  default: "h-9 px-3 py-2",
  sm: "h-8 rounded-md px-3 text-xs",
  lg: "h-10 rounded-md px-8",
  icon: "h-9 w-9",
};

export type ButtonVariant = keyof typeof variantClasses;
export type ButtonSize = keyof typeof sizeClasses;

export interface ButtonProps
  extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: ButtonSize;
  loading?: boolean;
}

function Spinner() {
  return (
    <svg
      className="animate-spin"
      viewBox="0 0 24 24"
      fill="none"
      aria-hidden="true"
    >
      <circle
        cx="12"
        cy="12"
        r="10"
        stroke="currentColor"
        strokeWidth="4"
        opacity="0.25"
      />
      <path
        d="M22 12a10 10 0 0 0-10-10v4a6 6 0 0 1 6 6h4z"
        fill="currentColor"
      />
    </svg>
  );
}

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  (
    {
      className,
      variant = "default",
      size = "default",
      loading = false,
      disabled,
      children,
      type = "button",
      ...props
    },
    ref,
  ) => {
    const isDisabled = disabled || loading;
    return (
      <button
        ref={ref}
        data-slot="button"
        type={type}
        disabled={isDisabled}
        aria-busy={loading || undefined}
        className={cn(
          baseClasses,
          variantClasses[variant],
          sizeClasses[size],
          className,
        )}
        {...props}
      >
        {loading ? <Spinner /> : null}
        {children}
      </button>
    );
  },
);
Button.displayName = "Button";

export function buttonClassName(
  variant: ButtonVariant = "default",
  size: ButtonSize = "default",
  className?: string,
) {
  return cn(baseClasses, variantClasses[variant], sizeClasses[size], className);
}
