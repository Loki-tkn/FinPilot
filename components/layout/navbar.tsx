"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import {
  Bell,
  ChevronDown,
  Info,
  LogOut,
  Menu,
  Plus,
  Settings,
  ShieldCheck,
  Sparkles,
  TriangleAlert,
  User,
} from "lucide-react";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { useFinance } from "@/components/providers/finance-provider";
import { initials } from "@/lib/format";
import { buildInsights } from "@/lib/insights";
import { authService } from "@/services/auth.service";
import { cn } from "@/lib/utils";

const PAGE_TITLES: Record<string, string> = {
  "/dashboard": "Tổng quan",
  "/dashboard/transactions": "Giao dịch",
  "/dashboard/goals": "Mục tiêu tiết kiệm",
  "/dashboard/scanner": "Scan sản phẩm",
  "/dashboard/purchase": "Purchase Coach",
  "/dashboard/coach": "AI Coach",
  "/dashboard/settings": "Cài đặt",
};

const TONE_ICON = {
  success: { icon: ShieldCheck, className: "text-emerald-600 bg-emerald-50" },
  warning: { icon: TriangleAlert, className: "text-amber-600 bg-amber-50" },
  info: { icon: Info, className: "text-brand-600 bg-brand-50" },
};

export function Navbar({ onOpenSidebar }: { onOpenSidebar: () => void }) {
  const pathname = usePathname();
  const router = useRouter();
  const { snapshot } = useFinance();
  const [today, setToday] = useState<string>("");

  useEffect(() => {
    setToday(
      new Date().toLocaleDateString("vi-VN", {
        weekday: "long",
        day: "2-digit",
        month: "2-digit",
      }),
    );
  }, []);

  const insights = useMemo(() => (snapshot ? buildInsights(snapshot) : []), [snapshot]);
  const title = PAGE_TITLES[pathname] ?? "Tổng quan";

  const handleSignOut = () => {
    authService.signOut();
    router.push("/login");
  };

  return (
    <header className="sticky top-0 z-30 border-b border-border/70 bg-white/85 backdrop-blur-xl">
      <div className="flex h-16 items-center gap-3 px-4 sm:px-6 lg:px-8">
        <Button
          variant="ghost"
          size="icon"
          className="lg:hidden"
          onClick={onOpenSidebar}
          aria-label="Mở menu"
        >
          <Menu className="h-5 w-5" />
        </Button>

        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2 text-xs text-muted-foreground">
            <span>FinPilot</span>
            <span className="text-border">/</span>
            <span className="truncate font-medium text-navy-700">{title}</span>
          </div>
          {today && <p className="mt-0.5 hidden text-[11px] capitalize text-muted-foreground/70 sm:block">{today}</p>}
        </div>

        <Button asChild size="sm" className="hidden sm:inline-flex">
          <Link href="/dashboard/transactions?new=1">
            <Plus className="h-4 w-4" />
            Thêm giao dịch
          </Link>
        </Button>

        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <button
              type="button"
              className="relative grid h-10 w-10 place-items-center rounded-xl text-muted-foreground transition-colors hover:bg-muted"
              aria-label="Thông báo"
            >
              <Bell className="h-[18px] w-[18px]" />
              {insights.length > 0 && (
                <span className="absolute right-2 top-2 h-2 w-2 rounded-full bg-rose-500 ring-2 ring-white" />
              )}
            </button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="w-80">
            <DropdownMenuLabel className="flex items-center justify-between">
              <span>Thông báo thông minh</span>
              <span className="rounded-full bg-brand-50 px-2 py-0.5 text-[10px] text-brand-700">
                {insights.length} mới
              </span>
            </DropdownMenuLabel>
            <DropdownMenuSeparator />
            {insights.map((insight) => {
              const tone = TONE_ICON[insight.tone];
              const ToneIcon = tone.icon;
              return (
                <DropdownMenuItem key={insight.id} asChild>
                  <Link href={insight.href} className="items-start gap-3 py-3">
                    <span className={cn("mt-0.5 grid h-8 w-8 shrink-0 place-items-center rounded-lg", tone.className)}>
                      <ToneIcon className="h-4 w-4" />
                    </span>
                    <span className="min-w-0">
                      <span className="block text-sm font-medium text-navy-900">{insight.title}</span>
                      <span className="mt-0.5 line-clamp-2 block text-xs leading-relaxed text-muted-foreground">
                        {insight.description}
                      </span>
                    </span>
                  </Link>
                </DropdownMenuItem>
              );
            })}
            {insights.length === 0 && (
              <p className="px-3 py-6 text-center text-sm text-muted-foreground">
                Chưa có thông báo mới.
              </p>
            )}
            <DropdownMenuSeparator />
            <DropdownMenuItem asChild>
              <Link href="/dashboard/coach">
                <Sparkles className="h-4 w-4 text-brand-600" />
                Hỏi AI Coach
              </Link>
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>

        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <button
              type="button"
              className="flex items-center gap-2 rounded-xl p-1 pr-2 transition-colors hover:bg-muted"
            >
              <Avatar className="h-8 w-8">
                <AvatarFallback className="bg-navy-900 text-xs text-white">
                  {snapshot ? initials(snapshot.profile.name) : "FP"}
                </AvatarFallback>
              </Avatar>
              <span className="hidden max-w-[120px] truncate text-sm font-medium text-navy-800 md:block">
                {snapshot?.profile.name ?? "Người dùng"}
              </span>
              <ChevronDown className="hidden h-3.5 w-3.5 text-muted-foreground md:block" />
            </button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="w-64">
            <DropdownMenuLabel>
              <p className="text-sm font-medium text-navy-900">{snapshot?.profile.name}</p>
              <p className="truncate text-xs font-normal text-muted-foreground">
                {snapshot?.profile.email}
              </p>
            </DropdownMenuLabel>
            <DropdownMenuSeparator />
            <DropdownMenuItem asChild>
              <Link href="/dashboard/settings">
                <User className="h-4 w-4" />
                Hồ sơ cá nhân
              </Link>
            </DropdownMenuItem>
            <DropdownMenuItem asChild>
              <Link href="/dashboard/settings">
                <Settings className="h-4 w-4" />
                Cài đặt & tuỳ chọn
              </Link>
            </DropdownMenuItem>
            <DropdownMenuItem asChild>
              <Link href="/">
                <Sparkles className="h-4 w-4" />
                Về trang chủ
              </Link>
            </DropdownMenuItem>
            <DropdownMenuSeparator />
            <DropdownMenuItem onClick={handleSignOut} className="text-rose-600 focus:text-rose-700">
              <LogOut className="h-4 w-4" />
              Đăng xuất
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
    </header>
  );
}
