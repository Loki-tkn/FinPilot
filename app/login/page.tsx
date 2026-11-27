"use client";

import Link from "next/link";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { ArrowRight, CircleAlert, Eye, EyeOff, Loader2, Lock, Mail, Sparkles } from "lucide-react";
import { toast } from "sonner";
import { AuthLayout } from "@/components/auth/auth-layout";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { authService, DEMO_CREDENTIALS } from "@/services/auth.service";
import { USE_MOCK_API } from "@/services/api";

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [demoLoading, setDemoLoading] = useState(false);

  const finishSignIn = async (nextEmail: string, nextPassword: string) => {
    const session = await authService.signIn(nextEmail, nextPassword);
    toast.success(`Chào mừng trở lại, ${session.name}!`);
    router.push("/dashboard");
  };

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    setError(null);
    setLoading(true);
    try {
      await finishSignIn(email, password);
    } catch (cause) {
      const message = cause instanceof Error ? cause.message : "Đăng nhập thất bại.";
      setError(message);
    } finally {
      setLoading(false);
    }
  };

  const handleDemo = async () => {
    setError(null);
    setDemoLoading(true);
    try {
      setEmail(DEMO_CREDENTIALS.email);
      setPassword(DEMO_CREDENTIALS.password);
      await finishSignIn(DEMO_CREDENTIALS.email, DEMO_CREDENTIALS.password);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Không thể đăng nhập demo.");
    } finally {
      setDemoLoading(false);
    }
  };

  return (
    <AuthLayout
      asideTitle="Quay lại với kế hoạch tài chính của bạn."
      asideDescription="Mọi giao dịch, mục tiêu và phân tích vẫn ở đó. Đăng nhập để tiếp tục theo dõi dòng tiền và đưa ra quyết định mua thông minh hơn."
    >
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-navy-900">Chào mừng trở lại</h1>
        <p className="mt-1.5 text-sm text-muted-foreground">
          Đăng nhập để xem tổng quan tài chính và tiếp tục kế hoạch của bạn.
        </p>

        <div className="mt-6 rounded-2xl border border-brand-100 bg-brand-50/60 p-4">
          <div className="flex items-start gap-3">
            <span className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-white text-brand-600 shadow-sm">
              <Sparkles className="h-4 w-4" />
            </span>
            <div className="min-w-0 flex-1">
              <p className="text-sm font-medium text-navy-900">Tài khoản demo có sẵn</p>
              <p className="mt-1 break-all text-xs text-muted-foreground">
                {DEMO_CREDENTIALS.email} · {DEMO_CREDENTIALS.password}
              </p>
              <Button
                type="button"
                size="sm"
                className="mt-2.5"
                onClick={() => void handleDemo()}
                disabled={demoLoading}
              >
                {demoLoading ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                ) : (
                  <Sparkles className="h-3.5 w-3.5" />
                )}
                Đăng nhập bằng tài khoản demo
              </Button>
            </div>
          </div>
        </div>

        <form onSubmit={handleSubmit} className="mt-6 space-y-4">
          <div className="space-y-2">
            <Label htmlFor="login-email">Email</Label>
            <div className="relative">
              <Mail className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
              <Input
                id="login-email"
                type="email"
                autoComplete="email"
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                placeholder="ban@email.com"
                className="pl-9"
                required
              />
            </div>
          </div>

          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <Label htmlFor="login-password">Mật khẩu</Label>
              <span className="text-xs text-muted-foreground">Tối thiểu 6 ký tự</span>
            </div>
            <div className="relative">
              <Lock className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
              <Input
                id="login-password"
                type={showPassword ? "text" : "password"}
                autoComplete="current-password"
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                placeholder="••••••••"
                className="pl-9 pr-10"
                required
              />
              <button
                type="button"
                onClick={() => setShowPassword((value) => !value)}
                className="absolute right-2 top-1/2 -translate-y-1/2 rounded-lg p-1.5 text-muted-foreground hover:bg-muted"
                aria-label={showPassword ? "Ẩn mật khẩu" : "Hiện mật khẩu"}
              >
                {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
              </button>
            </div>
          </div>

          {error && (
            <div className="flex items-start gap-2 rounded-xl bg-rose-50 px-3 py-2.5 text-xs text-rose-700">
              <CircleAlert className="mt-0.5 h-3.5 w-3.5 shrink-0" />
              {error}
            </div>
          )}

          <Button type="submit" className="w-full" size="lg" disabled={loading || demoLoading}>
            {loading ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
            Đăng nhập
            {!loading && <ArrowRight className="h-4 w-4" />}
          </Button>
        </form>

        <p className="mt-6 text-center text-sm text-muted-foreground">
          Chưa có tài khoản?{" "}
          <Link href="/register" className="font-medium text-brand-600 hover:text-brand-700">
            Đăng ký miễn phí
          </Link>
        </p>

        <p className="mt-6 text-center text-[11px] leading-relaxed text-muted-foreground/80">
          {USE_MOCK_API
            ? "Đây là giao diện demo. Mật khẩu không được kiểm tra với máy chủ nào và phiên đăng nhập chỉ lưu trên trình duyệt của bạn."
            : "Phiên đăng nhập được bảo vệ bằng JWT. Mật khẩu được mã hoá một chiều trên máy chủ FinPilot."}
        </p>
      </div>
    </AuthLayout>
  );
}
