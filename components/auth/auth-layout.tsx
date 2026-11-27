import Link from "next/link";
import type { ReactNode } from "react";
import { ArrowLeft, Layers, ShieldCheck, Sparkles, TrendingUp } from "lucide-react";
import { Logo } from "@/components/shared/logo";
import { USE_MOCK_API } from "@/services/api";

const BULLETS = [
  { icon: TrendingUp, text: "Theo dõi dòng tiền bằng VND, rõ từng đồng" },
  { icon: ShieldCheck, text: "Quỹ an toàn và mục tiêu được tính tự động" },
  { icon: Sparkles, text: "Coach phân tích trước khi bạn quyết định mua" },
];

interface AuthLayoutProps {
  children: ReactNode;
  asideTitle: string;
  asideDescription: string;
}

export function AuthLayout({ children, asideTitle, asideDescription }: AuthLayoutProps) {
  return (
    <div className="min-h-screen bg-white lg:grid lg:grid-cols-[1.05fr_1fr]">
      <aside className="relative hidden overflow-hidden bg-navy-950 px-12 py-10 lg:flex lg:flex-col lg:justify-between">
        <div className="grid-pattern pointer-events-none absolute inset-0 opacity-20" aria-hidden />
        <div
          className="pointer-events-none absolute -right-24 top-1/4 h-80 w-80 rounded-full bg-brand-500/25 blur-3xl"
          aria-hidden
        />
        <div className="relative">
          <Logo variant="light" />
        </div>

        <div className="relative max-w-md">
          <span className="inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/5 px-3 py-1 text-[11px] text-brand-200">
            <Sparkles className="h-3.5 w-3.5" />
            AI Personal Finance
          </span>
          <h2 className="mt-5 text-balance text-3xl font-semibold leading-tight tracking-tight text-white">
            {asideTitle}
          </h2>
          <p className="mt-3 text-sm leading-relaxed text-white/50">{asideDescription}</p>

          <div className="mt-8 space-y-3">
            {BULLETS.map((bullet) => {
              const Icon = bullet.icon;
              return (
                <div key={bullet.text} className="flex items-center gap-3 text-sm text-white/70">
                  <span className="grid h-8 w-8 shrink-0 place-items-center rounded-lg border border-white/10 bg-white/5 text-brand-300">
                    <Icon className="h-4 w-4" />
                  </span>
                  {bullet.text}
                </div>
              );
            })}
          </div>
        </div>

        <div className="relative rounded-2xl border border-white/10 bg-white/[0.04] p-5">
          <div className="flex items-start gap-3">
            <span className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-brand-500/20 text-brand-200">
              <Layers className="h-4 w-4" />
            </span>
            <div>
              <p className="text-sm font-medium text-white">Dữ liệu mẫu người Việt</p>
              <p className="mt-1 text-xs leading-relaxed text-white/45">
                {USE_MOCK_API
                  ? "Lương, hóa đơn, Grab, Shopee, mục tiêu du lịch… tất cả bằng VND và lưu trên trình duyệt của bạn."
                  : "Lương, hóa đơn, Grab, Shopee, mục tiêu du lịch… tất cả bằng VND và được bảo vệ trong tài khoản FinPilot của bạn."}
              </p>
            </div>
          </div>
        </div>
      </aside>

      <main className="flex min-h-screen flex-col">
        <div className="flex items-center justify-between px-5 py-5 lg:hidden">
          <Logo />
          <Link
            href="/"
            className="inline-flex items-center gap-1 text-xs text-muted-foreground hover:text-navy-900"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Trang chủ
          </Link>
        </div>

        <div className="flex flex-1 items-center justify-center px-5 py-10 sm:px-8">
          <div className="w-full max-w-[420px]">{children}</div>
        </div>

        <footer className="px-6 pb-7 text-center text-[11px] text-muted-foreground">
          {USE_MOCK_API
            ? "Bản demo frontend · Không kết nối ngân hàng hay AI bên ngoài"
            : "FinPilot · JWT, PostgreSQL và Gemini chạy phía máy chủ"}
        </footer>
      </main>
    </div>
  );
}
