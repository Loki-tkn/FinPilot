import Link from "next/link";
import {
  ArrowRight,
  ArrowUpRight,
  BarChart3,
  CheckCircle2,
  CircleAlert,
  PiggyBank,
  ScanLine,
  ShieldCheck,
  Sparkles,
  Target,
  TrendingUp,
  Wallet,
  XCircle,
} from "lucide-react";
import { Logo } from "@/components/shared/logo";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { HeroPreview } from "@/components/landing/hero-preview";

const NAV_LINKS = [
  { href: "#features", label: "Tính năng" },
  { href: "#how", label: "Cách hoạt động" },
  { href: "#decisions", label: "Quyết định mua" },
];

const FEATURES = [
  {
    icon: Wallet,
    title: "Dòng tiền trong một màn hình",
    description:
      "Số dư, thu nhập, chi tiêu và tỷ lệ tiết kiệm được tính tự động từ mọi giao dịch bạn ghi lại.",
    points: ["Biểu đồ thu chi 6 tháng", "Phân tích theo danh mục", "Giao dịch bằng VND"],
    accent: "bg-brand-50 text-brand-600",
  },
  {
    icon: ScanLine,
    title: "Quét sản phẩm trước khi mua",
    description:
      "Tải ảnh hoặc nhập tên món đồ. FinPilot nhận diện sản phẩm và chuẩn bị dữ liệu cho quyết định mua.",
    points: ["Nhận diện từ hình ảnh", "Giá tham khảo thị trường", "Không gọi AI bên ngoài"],
    accent: "bg-violet-50 text-violet-600",
  },
  {
    icon: Sparkles,
    title: "Coach hiểu con số của bạn",
    description:
      "Hỏi Coach về chi tiêu, tiết kiệm hay một món đồ cụ thể. Câu trả lời dựa trên dữ liệu tài chính của chính bạn.",
    points: ["Phân tích chi tiêu tháng", "Gợi ý phân bổ 50–30–20", "Kịch bản phản hồi mẫu"],
    accent: "bg-emerald-50 text-emerald-600",
  },
];

const STEPS = [
  {
    number: "01",
    title: "Ghi lại dòng tiền",
    description:
      "Thêm giao dịch thu chi, hoặc dùng ngay bộ dữ liệu demo để trải nghiệm toàn bộ luồng.",
    icon: Wallet,
  },
  {
    number: "02",
    title: "Đặt mục tiêu & quỹ an toàn",
    description:
      "Chọn số tháng chi phí cần giữ lại, đặt mục tiêu tiết kiệm và mức góp hàng tháng.",
    icon: Target,
  },
  {
    number: "03",
    title: "Hỏi trước khi thanh toán",
    description:
      "Quét món đồ, xem khả năng chi trả và tác động mục tiêu rồi mới quyết định BUY, WAIT hay AVOID.",
    icon: ScanLine,
  },
];

const DECISIONS = [
  {
    label: "BUY",
    icon: CheckCircle2,
    title: "Mua ngay",
    description: "Sau khi mua vẫn giữ được quỹ an toàn và không làm chậm mục tiêu quan trọng.",
    bg: "bg-emerald-500/10",
    border: "border-emerald-400/30",
    text: "text-emerald-300",
  },
  {
    label: "WAIT",
    icon: CircleAlert,
    title: "Chờ thêm",
    description: "Đủ tiền nhưng chưa an toàn. FinPilot cho biết cần chờ bao nhiêu tháng.",
    bg: "bg-amber-500/10",
    border: "border-amber-400/30",
    text: "text-amber-300",
  },
  {
    label: "AVOID",
    icon: XCircle,
    title: "Bỏ qua",
    description: "Vượt quá vùng an toàn tài chính. Tập trung vào mục tiêu trước.",
    bg: "bg-rose-500/10",
    border: "border-rose-400/30",
    text: "text-rose-300",
  },
];

export default function LandingPage() {
  return (
    <div className="min-h-screen bg-white">
      <header className="sticky top-0 z-40 border-b border-border/60 bg-white/80 backdrop-blur-xl">
        <div className="mx-auto flex h-16 max-w-[1200px] items-center justify-between px-5">
          <Logo />
          <nav className="hidden items-center gap-7 md:flex">
            {NAV_LINKS.map((link) => (
              <a
                key={link.href}
                href={link.href}
                className="text-sm text-muted-foreground transition-colors hover:text-navy-900"
              >
                {link.label}
              </a>
            ))}
          </nav>
          <div className="flex items-center gap-2">
            <Button variant="ghost" size="sm" asChild className="hidden sm:inline-flex">
              <Link href="/login">Đăng nhập</Link>
            </Button>
            <Button size="sm" asChild>
              <Link href="/register">
                Bắt đầu
                <ArrowRight className="h-4 w-4" />
              </Link>
            </Button>
          </div>
        </div>
      </header>

      <section className="relative overflow-hidden bg-gradient-to-b from-brand-50/60 via-white to-white">
        <div
          className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_top_right,rgba(37,99,235,0.12),transparent_55%)]"
          aria-hidden
        />
        <div className="grid-pattern pointer-events-none absolute inset-0 opacity-40 [mask-image:linear-gradient(to_bottom,black,transparent_76%)]" aria-hidden />

        <div className="relative mx-auto grid max-w-[1200px] items-center gap-14 px-5 pb-20 pt-14 lg:grid-cols-[1.02fr_1fr] lg:gap-10 lg:pb-28 lg:pt-20">
          <div>
            <div className="inline-flex items-center gap-2 rounded-full border border-brand-100 bg-white/80 px-3 py-1 text-xs text-brand-700 shadow-sm">
              <span className="relative flex h-1.5 w-1.5">
                <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-brand-500 opacity-75" />
                <span className="relative inline-flex h-1.5 w-1.5 rounded-full bg-brand-600" />
              </span>
              Trợ lý tài chính cá nhân bằng tiếng Việt
            </div>

            <h1 className="mt-5 text-balance text-4xl font-semibold leading-[1.08] tracking-tight text-navy-900 sm:text-5xl lg:text-[54px]">
              Biết rõ nên mua gì
              <br />
              <span className="bg-gradient-to-r from-brand-600 via-brand-500 to-sky-500 bg-clip-text text-transparent">
                trước khi bấm thanh toán.
              </span>
            </h1>

            <p className="mt-5 max-w-xl text-base leading-relaxed text-muted-foreground sm:text-lg">
              FinPilot gộp dòng tiền, mục tiêu tiết kiệm và quyết định mua sắm vào một nơi. Mỗi món
              đồ đều được đánh giá dựa trên số dư, quỹ an toàn và mục tiêu của bạn.
            </p>

            <div className="mt-7 flex flex-wrap items-center gap-3">
              <Button size="lg" asChild>
                <Link href="/register">
                  Bắt đầu miễn phí
                  <ArrowRight className="h-4 w-4" />
                </Link>
              </Button>
              <Button size="lg" variant="outline" asChild>
                <Link href="/login">
                  Xem bản demo
                  <ArrowUpRight className="h-4 w-4" />
                </Link>
              </Button>
            </div>

            <div className="mt-5 flex flex-wrap items-center gap-x-5 gap-y-2 text-xs text-muted-foreground">
              <span className="inline-flex items-center gap-1.5">
                <ShieldCheck className="h-3.5 w-3.5 text-emerald-600" />
                Tài khoản demo có sẵn
              </span>
              <span className="inline-flex items-center gap-1.5">
                <PiggyBank className="h-3.5 w-3.5 text-brand-600" />
                Dữ liệu lưu trên trình duyệt
              </span>
              <span className="inline-flex items-center gap-1.5">
                <Sparkles className="h-3.5 w-3.5 text-violet-500" />
                Không gọi AI bên ngoài
              </span>
            </div>
          </div>

          <HeroPreview />
        </div>
      </section>

      <section className="border-y border-border/60 bg-white">
        <div className="mx-auto grid max-w-[1200px] divide-y divide-border/60 px-5 py-7 sm:grid-cols-3 sm:divide-x sm:divide-y-0">
          {[
            { icon: ScanLine, title: "3 kết luận rõ ràng", text: "BUY · WAIT · AVOID" },
            { icon: TrendingUp, title: "Dự báo 6 tháng", text: "Số dư và dòng tiền" },
            { icon: BarChart3, title: "Dữ liệu bằng VND", text: "Thói quen chi tiêu Việt Nam" },
          ].map((item) => {
            const Icon = item.icon;
            return (
              <div key={item.title} className="flex items-center gap-3 px-2 py-3 sm:justify-center">
                <span className="grid h-9 w-9 place-items-center rounded-xl bg-brand-50 text-brand-600">
                  <Icon className="h-4 w-4" />
                </span>
                <div>
                  <p className="text-sm font-medium text-navy-900">{item.title}</p>
                  <p className="text-xs text-muted-foreground">{item.text}</p>
                </div>
              </div>
            );
          })}
        </div>
      </section>

      <section id="features" className="mx-auto max-w-[1200px] px-5 py-20 lg:py-24">
        <div className="mx-auto max-w-2xl text-center">
          <Badge variant="default" className="mb-4">
            Tính năng
          </Badge>
          <h2 className="text-balance text-3xl font-semibold tracking-tight text-navy-900 sm:text-4xl">
            Một nơi cho mọi quyết định tài chính
          </h2>
          <p className="mt-3 text-muted-foreground">
            Không cần bảng tính phức tạp. FinPilot biến dữ liệu chi tiêu hằng ngày thành những lựa
            chọn rõ ràng.
          </p>
        </div>

        <div className="mt-12 grid gap-5 md:grid-cols-3">
          {FEATURES.map((feature) => {
            const Icon = feature.icon;
            return (
              <div
                key={feature.title}
                className="group rounded-2xl border border-border/70 bg-white p-6 shadow-card transition-all hover:-translate-y-1 hover:shadow-float"
              >
                <span className={`grid h-11 w-11 place-items-center rounded-xl ${feature.accent}`}>
                  <Icon className="h-5 w-5" />
                </span>
                <h3 className="mt-5 text-lg font-semibold text-navy-900">{feature.title}</h3>
                <p className="mt-2 text-sm leading-relaxed text-muted-foreground">
                  {feature.description}
                </p>
                <ul className="mt-4 space-y-2">
                  {feature.points.map((point) => (
                    <li key={point} className="flex items-start gap-2 text-xs text-navy-700">
                      <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-500" />
                      {point}
                    </li>
                  ))}
                </ul>
              </div>
            );
          })}
        </div>
      </section>

      <section id="how" className="bg-muted/40 py-20 lg:py-24">
        <div className="mx-auto max-w-[1200px] px-5">
          <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
            <div className="max-w-xl">
              <Badge variant="default" className="mb-4">
                Cách hoạt động
              </Badge>
              <h2 className="text-balance text-3xl font-semibold tracking-tight text-navy-900 sm:text-4xl">
                Ba bước để chi tiêu có căn cứ
              </h2>
            </div>
            <p className="max-w-sm text-sm leading-relaxed text-muted-foreground">
              Toàn bộ luồng được thiết kế để bạn ra quyết định trong vòng chưa tới một phút.
            </p>
          </div>

          <div className="relative mt-12 grid gap-5 md:grid-cols-3">
            <div className="pointer-events-none absolute left-0 right-0 top-12 hidden h-px bg-gradient-to-r from-transparent via-brand-200 to-transparent md:block" />
            {STEPS.map((step) => {
              const Icon = step.icon;
              return (
                <div key={step.number} className="relative rounded-2xl border border-border/70 bg-white p-6 shadow-card">
                  <div className="flex items-center justify-between">
                    <span className="grid h-10 w-10 place-items-center rounded-xl bg-navy-900 text-white">
                      <Icon className="h-4 w-4" />
                    </span>
                    <span className="text-2xl font-semibold tracking-tight text-brand-100">
                      {step.number}
                    </span>
                  </div>
                  <h3 className="mt-5 text-base font-semibold text-navy-900">{step.title}</h3>
                  <p className="mt-2 text-sm leading-relaxed text-muted-foreground">
                    {step.description}
                  </p>
                </div>
              );
            })}
          </div>
        </div>
      </section>

      <section id="decisions" className="mx-auto max-w-[1200px] px-5 py-20 lg:py-24">
        <div className="relative overflow-hidden rounded-3xl bg-navy-950 px-6 py-12 sm:px-10 lg:px-14 lg:py-16">
          <div className="grid-pattern pointer-events-none absolute inset-0 opacity-20" aria-hidden />
          <div
            className="pointer-events-none absolute -right-20 -top-24 h-72 w-72 rounded-full bg-brand-500/20 blur-3xl"
            aria-hidden
          />

          <div className="relative grid gap-10 lg:grid-cols-[0.9fr_1.1fr] lg:items-center">
            <div>
              <span className="inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/5 px-3 py-1 text-xs text-brand-200">
                <Sparkles className="h-3.5 w-3.5" />
                Purchase Coach
              </span>
              <h2 className="mt-4 text-balance text-3xl font-semibold tracking-tight text-white sm:text-4xl">
                Mỗi món đồ, một quyết định rõ ràng
              </h2>
              <p className="mt-3 max-w-md text-sm leading-relaxed text-white/55">
                Không còn cảm giác tội lỗi sau khi mua, cũng không bỏ lỡ thứ thực sự cần. FinPilot
                cân bằng giữa hiện tại và mục tiêu dài hạn.
              </p>
              <div className="mt-6 space-y-2.5 text-xs text-white/60">
                {[
                  "Giữ quỹ an toàn đủ số tháng chi phí",
                  "Tính mức ảnh hưởng tới từng mục tiêu",
                  "Mô phỏng số dư 6 tháng nếu mua hoặc chờ",
                ].map((line) => (
                  <div key={line} className="flex items-center gap-2">
                    <CheckCircle2 className="h-3.5 w-3.5 text-brand-300" />
                    {line}
                  </div>
                ))}
              </div>
              <Button className="mt-7 bg-white text-navy-900 hover:bg-white/90" asChild>
                <Link href="/login">
                  Thử Purchase Coach
                  <ArrowRight className="h-4 w-4" />
                </Link>
              </Button>
            </div>

            <div className="space-y-3">
              {DECISIONS.map((decision) => {
                const Icon = decision.icon;
                return (
                  <div
                    key={decision.label}
                    className={`flex items-start gap-4 rounded-2xl border ${decision.border} ${decision.bg} p-4 backdrop-blur`}
                  >
                    <span className={`grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-white/10 ${decision.text}`}>
                      <Icon className="h-5 w-5" />
                    </span>
                    <div>
                      <div className="flex items-center gap-2">
                        <span className={`text-sm font-bold tracking-wide ${decision.text}`}>
                          {decision.label}
                        </span>
                        <span className="text-sm text-white/80">· {decision.title}</span>
                      </div>
                      <p className="mt-1 text-xs leading-relaxed text-white/50">
                        {decision.description}
                      </p>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        </div>
      </section>

      <section className="mx-auto max-w-[1200px] px-5 pb-20 lg:pb-24">
        <div className="grid items-center gap-10 lg:grid-cols-2">
          <div>
            <Badge variant="default" className="mb-4">
              AI Coach
            </Badge>
            <h2 className="text-balance text-3xl font-semibold tracking-tight text-navy-900 sm:text-4xl">
              Người đồng hành không phán xét
            </h2>
            <p className="mt-3 max-w-lg text-sm leading-relaxed text-muted-foreground">
              Coach trả lời dựa trên con số thật của bạn: tháng này chi bao nhiêu, mục tiêu nào đang
              chậm, nên phân bổ thu nhập thế nào. Mọi phản hồi trong bản demo là kịch bản mẫu, sẵn
              sàng thay bằng AI thật khi kết nối backend.
            </p>
            <div className="mt-6 grid gap-3 sm:grid-cols-2">
              {[
                { title: "Hiểu ngữ cảnh", text: "Số dư, thu nhập, mục tiêu, danh mục" },
                { title: "Trả lời ngắn gọn", text: "Kèm số liệu và hành động cụ thể" },
                { title: "Không phán xét", text: "Tập trung vào lựa chọn tiếp theo" },
                { title: "Riêng tư", text: "Dữ liệu demo chỉ nằm trên máy bạn" },
              ].map((item) => (
                <div key={item.title} className="rounded-xl border border-border/70 bg-white p-3.5">
                  <p className="text-xs font-semibold text-navy-900">{item.title}</p>
                  <p className="mt-0.5 text-[11px] text-muted-foreground">{item.text}</p>
                </div>
              ))}
            </div>
          </div>

          <div className="rounded-3xl border border-border/70 bg-gradient-to-b from-muted/60 to-white p-5 shadow-card">
            <div className="rounded-2xl border border-border bg-white p-4 shadow-sm">
              <div className="flex items-center gap-2.5 border-b border-border/60 pb-3">
                <span className="grid h-8 w-8 place-items-center rounded-lg bg-brand-600 text-white">
                  <Sparkles className="h-4 w-4" />
                </span>
                <div>
                  <p className="text-xs font-semibold text-navy-900">FinPilot Coach</p>
                  <p className="text-[10px] text-emerald-600">Trực tuyến</p>
                </div>
              </div>
              <div className="space-y-3 pt-3">
                <div className="ml-auto w-fit max-w-[85%] rounded-2xl rounded-br-md bg-brand-600 px-3.5 py-2.5 text-[11px] text-white">
                  Tôi có nên mua iPhone 16 Pro Max không?
                </div>
                <div className="w-fit max-w-[90%] whitespace-pre-line rounded-2xl rounded-bl-md bg-muted/70 px-3.5 py-2.5 text-[11px] leading-relaxed text-navy-800">
                  {"Món đồ này chiếm gần 1 tháng thu nhập và làm quỹ an toàn hụt khoảng 7 triệu.\n\nMình khuyên WAIT: chờ 2 tháng, hoặc chọn bản 128GB để giữ quỹ an toàn."}
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {["Xem mục tiêu bị ảnh hưởng", "Gợi ý phương án thay thế"].map((chip) => (
                    <span
                      key={chip}
                      className="rounded-full border border-border px-2.5 py-1 text-[10px] text-muted-foreground"
                    >
                      {chip}
                    </span>
                  ))}
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      <section className="mx-auto max-w-[1200px] px-5 pb-20">
        <div className="relative overflow-hidden rounded-3xl bg-gradient-to-br from-brand-600 to-brand-700 px-6 py-12 text-center shadow-glow sm:px-12">
          <div className="grid-pattern absolute inset-0 opacity-20" aria-hidden />
          <div className="relative">
            <h2 className="text-balance text-3xl font-semibold tracking-tight text-white sm:text-4xl">
              Bắt đầu quản lý tiền theo cách của bạn
            </h2>
            <p className="mx-auto mt-3 max-w-xl text-sm leading-relaxed text-brand-100">
              Trải nghiệm ngay với tài khoản demo, dữ liệu Việt Nam và toàn bộ luồng quyết định mua.
              Không cần thẻ, không cần cấu hình.
            </p>
            <div className="mt-7 flex flex-wrap items-center justify-center gap-3">
              <Button size="lg" className="bg-white text-brand-700 hover:bg-brand-50" asChild>
                <Link href="/register">
                  Tạo tài khoản
                  <ArrowRight className="h-4 w-4" />
                </Link>
              </Button>
              <Button
                size="lg"
                variant="outline"
                className="border-white/30 bg-white/5 text-white hover:bg-white/15 hover:text-white"
                asChild
              >
                <Link href="/login">Đăng nhập demo</Link>
              </Button>
            </div>
          </div>
        </div>
      </section>

      <footer className="border-t border-border/70 bg-white">
        <div className="mx-auto max-w-[1200px] px-5 py-10">
          <div className="flex flex-col justify-between gap-8 sm:flex-row">
            <div className="max-w-xs">
              <Logo />
              <p className="mt-3 text-xs leading-relaxed text-muted-foreground">
                Trợ lý tài chính cá nhân và quyết định mua sắm thông minh cho người Việt.
              </p>
            </div>
            <div className="grid grid-cols-2 gap-10 text-xs sm:grid-cols-3">
              <div>
                <p className="mb-2 font-semibold text-navy-900">Sản phẩm</p>
                <div className="space-y-1.5 text-muted-foreground">
                  <a href="#features" className="block hover:text-navy-900">Tính năng</a>
                  <a href="#decisions" className="block hover:text-navy-900">Purchase Coach</a>
                  <a href="#how" className="block hover:text-navy-900">Cách hoạt động</a>
                </div>
              </div>
              <div>
                <p className="mb-2 font-semibold text-navy-900">Tài khoản</p>
                <div className="space-y-1.5 text-muted-foreground">
                  <Link href="/login" className="block hover:text-navy-900">Đăng nhập</Link>
                  <Link href="/register" className="block hover:text-navy-900">Đăng ký</Link>
                  <Link href="/dashboard" className="block hover:text-navy-900">Xem dashboard</Link>
                </div>
              </div>
              <div>
                <p className="mb-2 font-semibold text-navy-900">Prototype</p>
                <p className="leading-relaxed text-muted-foreground">
                  Frontend demo. Không kết nối ngân hàng, backend hay AI bên ngoài.
                </p>
              </div>
            </div>
          </div>
          <div className="mt-8 flex flex-col items-start justify-between gap-2 border-t border-border/60 pt-5 text-[11px] text-muted-foreground sm:flex-row sm:items-center">
            <span>© {new Date().getFullYear()} FinPilot. Bản demo phục vụ trình diễn sản phẩm.</span>
            <span>Made for Vietnamese wallets · VND</span>
          </div>
        </div>
      </footer>
    </div>
  );
}
