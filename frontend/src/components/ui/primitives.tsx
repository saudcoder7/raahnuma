import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const buttonVariants = cva(
  "inline-flex min-h-[44px] items-center justify-center gap-2 rounded-full px-5 py-2 text-sm font-medium transition-colors disabled:pointer-events-none disabled:opacity-50",
  {
    variants: {
      variant: {
        primary: "bg-accent text-on-accent hover:opacity-90",
        secondary:
          "border border-line bg-panel2 text-text hover:bg-chip",
        ghost: "bg-transparent text-text hover:bg-chip",
        danger:
          "border border-red-500/30 bg-red-500/10 text-red-700 dark:text-red-300 hover:bg-red-500/20",
      },
      size: {
        default: "min-h-[44px] px-5",
        sm: "min-h-[44px] px-3.5 text-xs",
        icon: "min-h-[44px] min-w-[44px] px-0",
      },
    },
    defaultVariants: {
      variant: "primary",
      size: "default",
    },
  }
);

export interface ButtonProps
  extends React.ButtonHTMLAttributes<HTMLButtonElement>,
    VariantProps<typeof buttonVariants> {}

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant, size, type = "button", ...props }, ref) => (
    <button
      ref={ref}
      type={type}
      className={cn(buttonVariants({ variant, size }), className)}
      {...props}
    />
  )
);
Button.displayName = "Button";

export function Card({
  className,
  ...props
}: React.HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      className={cn(
        "rounded-card border border-line bg-panel text-text shadow-sm",
        className
      )}
      {...props}
    />
  );
}

export function Badge({
  className,
  variant = "chip",
  ...props
}: React.HTMLAttributes<HTMLSpanElement> & {
  variant?: "chip" | "accent" | "warning" | "success";
}) {
  const styles = {
    chip: "bg-chip text-text border-line",
    accent: "bg-accent text-on-accent border-transparent",
    warning:
      "bg-amber-500/15 text-amber-800 dark:text-amber-200 border-amber-500/30",
    success:
      "bg-emerald-500/15 text-emerald-800 dark:text-emerald-200 border-emerald-500/30",
  };
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-full border px-3 py-1 text-xs font-medium",
        styles[variant],
        className
      )}
      {...props}
    />
  );
}

export const Input = React.forwardRef<
  HTMLInputElement,
  React.InputHTMLAttributes<HTMLInputElement>
>(({ className, ...props }, ref) => (
  <input
    ref={ref}
    className={cn(
      "min-h-[44px] w-full rounded-2xl border border-line bg-panel2 px-4 py-2 text-sm text-text placeholder:text-muted",
      className
    )}
    {...props}
  />
));
Input.displayName = "Input";

export const Textarea = React.forwardRef<
  HTMLTextAreaElement,
  React.TextareaHTMLAttributes<HTMLTextAreaElement>
>(({ className, ...props }, ref) => (
  <textarea
    ref={ref}
    className={cn(
      "w-full rounded-2xl border border-line bg-panel2 px-4 py-3 text-sm text-text placeholder:text-muted",
      className
    )}
    {...props}
  />
));
Textarea.displayName = "Textarea";
