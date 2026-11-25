import Link from "next/link";
import { cn } from "@/lib/utils";

interface LogoProps {
  href?: string;
  variant?: "dark" | "light";
  className?: string;
  showWordmark?: boolean;
}

export function Logo({ href = "/", variant = "dark", className, showWordmark = true }: LogoProps) {
  return (
    <Link href={href} className={cn("flex items-center gap-2.5", className)}>
      <span className="relative grid h-9 w-9 place-items-center overflow-hidden rounded-xl bg-gradient-to-br from-brand-500 to-brand-700 shadow-lg shadow-brand-600/25">
        <svg viewBox="0 0 24 24" fill="none" className="h-5 w-5">
          <path
            d="M4.5 16.5L9.5 11.5L13 15L19.5 7.5"
            stroke="white"
            strokeWidth="2.2"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
          <path
            d="M14.5 7.5H19.5V12.5"
            stroke="white"
            strokeWidth="2.2"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </svg>
      </span>
      {showWordmark && (
        <span
          className={cn(
            "text-lg font-semibold tracking-tight",
            variant === "light" ? "text-white" : "text-navy-900",
          )}
        >
          Fin<span className={variant === "light" ? "text-brand-300" : "text-brand-600"}>Pilot</span>
        </span>
      )}
    </Link>
  );
}
