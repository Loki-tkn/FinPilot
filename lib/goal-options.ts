import type { GoalColor } from "@/types";

export const GOAL_COLOR_STYLES: Record<
  GoalColor,
  { bar: string; chip: string; icon: string; dot: string; glow: string }
> = {
  blue: {
    bar: "bg-blue-500",
    chip: "bg-blue-50 text-blue-700",
    icon: "bg-blue-100 text-blue-600",
    dot: "bg-blue-500",
    glow: "from-blue-500/10",
  },
  teal: {
    bar: "bg-teal-500",
    chip: "bg-teal-50 text-teal-700",
    icon: "bg-teal-100 text-teal-600",
    dot: "bg-teal-500",
    glow: "from-teal-500/10",
  },
  violet: {
    bar: "bg-violet-500",
    chip: "bg-violet-50 text-violet-700",
    icon: "bg-violet-100 text-violet-600",
    dot: "bg-violet-500",
    glow: "from-violet-500/10",
  },
  amber: {
    bar: "bg-amber-500",
    chip: "bg-amber-50 text-amber-700",
    icon: "bg-amber-100 text-amber-600",
    dot: "bg-amber-500",
    glow: "from-amber-500/10",
  },
  emerald: {
    bar: "bg-emerald-500",
    chip: "bg-emerald-50 text-emerald-700",
    icon: "bg-emerald-100 text-emerald-600",
    dot: "bg-emerald-500",
    glow: "from-emerald-500/10",
  },
  rose: {
    bar: "bg-rose-500",
    chip: "bg-rose-50 text-rose-700",
    icon: "bg-rose-100 text-rose-600",
    dot: "bg-rose-500",
    glow: "from-rose-500/10",
  },
};

export const GOAL_COLOR_OPTIONS: { value: GoalColor; label: string }[] = [
  { value: "blue", label: "Xanh dương" },
  { value: "teal", label: "Xanh ngọc" },
  { value: "violet", label: "Tím" },
  { value: "amber", label: "Hổ phách" },
  { value: "emerald", label: "Xanh lá" },
  { value: "rose", label: "Hồng" },
];

export const GOAL_ICON_OPTIONS = [
  "ShieldCheck",
  "Plane",
  "Laptop",
  "Car",
  "GraduationCap",
  "Home",
  "PiggyBank",
  "Gift",
  "Heart",
  "Camera",
] as const;
