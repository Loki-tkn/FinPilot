"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useMemo } from "react";
import {
  ArrowLeftRight,
  BookOpen,
  LayoutDashboard,
  LogOut,
  ReceiptText,
  Settings,
  ShoppingCart,
  Sparkles,
  Target,
  TrendingUp,
} from "lucide-react";
import { Logo } from "@/components/shared/logo";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { useFinance } from "@/components/providers/finance-provider";
import { cn } from "@/lib/utils";
import { formatCurrency, formatPercent, initials } from "@/lib/format";
import { buildOverview, getAverageMonthly } from "@/lib/finance";
import { authService } from "@/services/auth.service";

const NAV_ITEMS = [
  { href: "/dashboard", label: "Tổng quan", icon: LayoutDashboard },
  { href: "/dashboard/transactions", label: "Giao dịch", icon: ArrowLeftRight },
  { href: "/dashboard/goals", label: "Mục tiêu", icon: Target },
];

const TOOL_ITEMS = [
  { href: "/dashboard/scanner", label: "Scan hóa đơn", icon: ReceiptText },
  { href: "/dashboard/purchase", label: "Purchase Coach", icon: ShoppingCart },
  { href: "/dashboard/coach", label: "AI Coach", icon: Sparkles, badge: "AI" },
  { href: "/dashboard/methodology", label: "Phương pháp", icon: BookOpen },
];

function isActive(pathname: string, href: string): boolean {
  if (href === "/dashboard") return pathname === href;
  return pathname === href || pathname.startsWith(`${href}/`);
}

export function SidebarContent({ onNavigate }: { onNavigate?: () => void }) {
  const pathname = usePathname();
  const router = useRouter();
  const { snapshot } = useFinance();

  const savings = useMemo(() => {
    if (!snapshot) return null;
    const average = getAverageMonthly(snapshot.transactions);
    const buffer = Math.max(
      average.expense * snapshot.profile.settings.safetyBufferMonths,
      1,
    );
    return {
      percent: Math.min(100, Math.round((snapshot.balance / buffer) * 100)),
      buffer,
      savingsRate: buildOverview(
        snapshot.profile,
        snapshot.balance,
        snapshot.transactions,
        snapshot.goals,
      ).savingsRate,
    };
  }, [snapshot]);

  const handleSignOut = () => {
    authService.signOut();
    router.push("/login");
  };

  return (
    <div className="flex h-full flex-col bg-navy-950 text-white">
      <div className="flex h-16 shrink-0 items-center justify-between px-5">
        <Logo href="/dashboard" variant="light" />
        <span className="rounded-full border border-white/10 bg-white/5 px-2 py-0.5 text-[10px] font-medium uppercase tracking-wide text-white/50">
          Beta
        </span>
      </div>

      <div className="px-3 pb-2">
        {snapshot && (
          <div className="flex items-center gap-3 rounded-2xl border border-white/10 bg-white/[0.04] px-3 py-2.5">
            <Avatar className="h-9 w-9">
              <AvatarFallback className="bg-brand-500/20 text-xs text-brand-200">
                {initials(snapshot.profile.name)}
              </AvatarFallback>
            </Avatar>
            <div className="min-w-0 flex-1">
              <p className="truncate text-sm font-medium text-white">{snapshot.profile.name}</p>
              <p className="truncate text-[11px] text-white/45">Gói {snapshot.profile.plan} · Cá nhân</p>
            </div>
          </div>
        )}
      </div>

      <nav className="scrollbar-slim flex-1 space-y-6 overflow-y-auto px-3 py-4">
        <div>
          <p className="px-3 pb-2 text-[10px] font-semibold uppercase tracking-[0.16em] text-white/35">
            Quản lý
          </p>
          <div className="space-y-1">
            {NAV_ITEMS.map((item) => {
              const active = isActive(pathname, item.href);
              const Icon = item.icon;
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  onClick={onNavigate}
                  className={cn(
                    "group relative flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm transition-colors",
                    active
                      ? "bg-white/[0.09] font-medium text-white"
                      : "text-white/55 hover:bg-white/[0.05] hover:text-white",
                  )}
                >
                  {active && (
                    <span className="absolute inset-y-2 left-0 w-0.5 rounded-full bg-brand-400" />
                  )}
                  <Icon
                    className={cn(
                      "h-[18px] w-[18px]",
                      active ? "text-brand-300" : "text-white/40 group-hover:text-white/70",
                    )}
                  />
                  {item.label}
                </Link>
              );
            })}
          </div>
        </div>

        <div>
          <p className="px-3 pb-2 text-[10px] font-semibold uppercase tracking-[0.16em] text-white/35">
            Trợ lý AI
          </p>
          <div className="space-y-1">
            {TOOL_ITEMS.map((item) => {
              const active = isActive(pathname, item.href);
              const Icon = item.icon;
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  onClick={onNavigate}
                  className={cn(
                    "group relative flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm transition-colors",
                    active
                      ? "bg-white/[0.09] font-medium text-white"
                      : "text-white/55 hover:bg-white/[0.05] hover:text-white",
                  )}
                >
                  {active && (
                    <span className="absolute inset-y-2 left-0 w-0.5 rounded-full bg-brand-400" />
                  )}
                  <Icon
                    className={cn(
                      "h-[18px] w-[18px]",
                      active ? "text-brand-300" : "text-white/40 group-hover:text-white/70",
                    )}
                  />
                  <span className="flex-1">{item.label}</span>
                  {item.badge && (
                    <span className="rounded-md bg-brand-500/20 px-1.5 py-0.5 text-[10px] font-semibold text-brand-200">
                      {item.badge}
                    </span>
                  )}
                </Link>
              );
            })}
          </div>
        </div>
      </nav>

      {snapshot && savings && (
        <div className="mx-3 mb-3 rounded-2xl border border-white/10 bg-gradient-to-br from-brand-500/20 via-brand-500/[0.06] to-transparent p-3.5">
          <div className="flex items-center justify-between text-[11px]">
            <span className="flex items-center gap-1.5 text-white/60">
              <TrendingUp className="h-3.5 w-3.5 text-brand-300" />
              Quỹ an toàn
            </span>
            <span className="font-semibold text-white/80">{savings.percent}%</span>
          </div>
          <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-white/10">
            <div
              className="h-full rounded-full bg-gradient-to-r from-brand-400 to-brand-300"
              style={{ width: `${savings.percent}%` }}
            />
          </div>
          <p className="mt-2 text-[11px] leading-relaxed text-white/45">
            Đã tích luỹ {formatCurrency(snapshot.balance)} / {formatCurrency(savings.buffer)}
          </p>
          <p className="mt-1 text-[11px] text-white/40">
            Tỷ lệ tiết kiệm tháng: <span className="text-brand-200">{formatPercent(savings.savingsRate)}</span>
          </p>
        </div>
      )}

      <div className="border-t border-white/10 p-3">
        {snapshot && (
          <div className="flex items-center gap-2 rounded-xl px-2 py-2">
            <div className="min-w-0 flex-1">
              <p className="truncate text-xs text-white/60">{snapshot.profile.email}</p>
            </div>
            <Link
              href="/dashboard/settings"
              onClick={onNavigate}
              className="rounded-lg p-2 text-white/50 transition-colors hover:bg-white/10 hover:text-white"
              aria-label="Cài đặt"
            >
              <Settings className="h-4 w-4" />
            </Link>
            <button
              type="button"
              onClick={handleSignOut}
              className="rounded-lg p-2 text-white/50 transition-colors hover:bg-white/10 hover:text-white"
              aria-label="Đăng xuất"
            >
              <LogOut className="h-4 w-4" />
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
