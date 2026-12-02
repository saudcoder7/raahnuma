"use client";

import { useId } from "react";
import { cn } from "@/lib/utils";

interface RaahnumaLogoProps {
  showWordmark?: boolean;
  size?: number;
  className?: string;
}

export function RaahnumaLogo({
  showWordmark = true,
  size = 40,
  className,
}: RaahnumaLogoProps) {
  const rawId = useId();
  const gradientId = `raahnuma-grad-${rawId.replace(/:/g, "")}`;

  return (
    <div className={cn("inline-flex items-center gap-3", className)}>
      <svg
        width={size}
        height={size}
        viewBox="0 0 40 40"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        aria-hidden="true"
        className="shrink-0"
      >
        <defs>
          <linearGradient
            id={gradientId}
            x1="0"
            y1="0"
            x2="40"
            y2="40"
            gradientUnits="userSpaceOnUse"
          >
            <stop offset="0%" stopColor="#8B6CFF" />
            <stop offset="100%" stopColor="#4F8BFF" />
          </linearGradient>
        </defs>
        <rect width="40" height="40" rx="12" fill={`url(#${gradientId})`} />
        <path
          d="M8 31C12 28 16 28 20 30C24 28 28 28 32 31V19C28 16 24 16 20 18C16 16 12 16 8 19Z"
          fill="#FFFFFF"
        />
        <path
          d="M20 18V30"
          stroke="#5B5BFF"
          strokeWidth="1.6"
          strokeLinecap="round"
        />
        <path
          d="M20 4.5L21.7 8.3L25.5 10L21.7 11.7L20 15.5L18.3 11.7L14.5 10L18.3 8.3Z"
          fill="#FFD166"
        />
      </svg>

      {showWordmark && (
        <div className="flex flex-col leading-tight">
          <span className="font-sans text-lg font-bold tracking-tight text-text">
            Raahnuma
          </span>
          <span
            dir="rtl"
            lang="ur"
            className="font-urdu text-sm font-bold text-accent"
          >
            راہنما
          </span>
        </div>
      )}
    </div>
  );
}
