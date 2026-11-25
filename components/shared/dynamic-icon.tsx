import {
  Briefcase,
  Camera,
  Car,
  CircleEllipsis,
  Clapperboard,
  Gift,
  GraduationCap,
  Heart,
  HeartPulse,
  Home,
  Laptop,
  PiggyBank,
  Plane,
  ReceiptText,
  ShieldCheck,
  ShoppingBag,
  TrendingUp,
  UtensilsCrossed,
  type LucideIcon,
} from "lucide-react";
import { cn } from "@/lib/utils";

export const ICON_MAP: Record<string, LucideIcon> = {
  Briefcase,
  Camera,
  Car,
  CircleEllipsis,
  Clapperboard,
  Gift,
  GraduationCap,
  Heart,
  HeartPulse,
  Home,
  Laptop,
  PiggyBank,
  Plane,
  ReceiptText,
  ShieldCheck,
  ShoppingBag,
  TrendingUp,
  UtensilsCrossed,
};

export function getIcon(name?: string): LucideIcon {
  if (!name) return CircleEllipsis;
  return ICON_MAP[name] ?? CircleEllipsis;
}

export function DynamicIcon({
  name,
  className,
}: {
  name?: string;
  className?: string;
}) {
  const Icon = getIcon(name);
  return <Icon className={cn("h-4 w-4", className)} aria-hidden="true" />;
}
