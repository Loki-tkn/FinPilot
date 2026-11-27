"use client";

import Link from "next/link";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { ArrowRight, CircleAlert, Eye, EyeOff, Loader2, Lock, Mail, User } from "lucide-react";
import { toast } from "sonner";
import { AuthLayout } from "@/components/auth/auth-layout";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { authService } from "@/services/auth.service";
import { profileService } from "@/services/profile.service";
import { USE_MOCK_API } from "@/services/api";

const INCOME_OPTIONS = [
  { value: "15000000", label: "15.000.000 ₫ / tháng" },
  { value: "20000000", label: "20.000.000 ₫ / tháng" },
  { value: "32000000", label: "32.000.000 ₫ / tháng" },
  { value: "50000000", label: "50.000.000 ₫ / tháng" },
];

export default function RegisterPage() {
  const router = useRouter();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [income, setIncome] = useState("32000000");
  const [showPassword, setShowPassword] = useState(false);
  const [agreed, setAgreed] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    setError(null);

    if (name.trim().length < 2) {
      setError("Vui lòng nhập họ và tên.");
      return;
    }
    if (password.length < 6) {
      setError("Mật khẩu cần ít nhất 6 ký tự.");
      return;
    }
    if (password !== confirm) {
      setError("Mật khẩu xác nhận không khớp.");
      return;
    }
    if (!agreed) {
      setError("Vui lòng đồng ý với điều khoản sử dụng của bản demo.");
      return;
    }

    setLoading(true);
    try {
      await authService.signUp(name, email, password);
      await profileService.update({
        name: name.trim(),
        email: email.trim(),
        monthlyIncome: Number(income),
      });
      toast.success("Tài khoản đã sẵn sàng. Chào mừng bạn đến với FinPilot!");
      router.push("/dashboard");
    } catch (cause) {
      const message = cause instanceof Error ? cause.message : "Đăng ký thất bại.";
      setError(message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <AuthLayout
      asideTitle="Bắt đầu hành trình tài chính có kế hoạch."
      asideDescription="Tạo tài khoản để theo dõi dòng tiền, đặt mục tiêu tiết kiệm và hỏi FinPilot trước mỗi quyết định mua. Bản demo không yêu cầu xác thực email."
    >
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-navy-900">Tạo tài khoản FinPilot</h1>
        <p className="mt-1.5 text-sm text-muted-foreground">
          Chỉ mất chưa tới một phút. Bạn có thể đổi mọi thông tin sau trong phần Cài đặt.
        </p>

        <form onSubmit={handleSubmit} className="mt-6 space-y-4">
          <div className="space-y-2">
            <Label htmlFor="register-name">Họ và tên</Label>
            <div className="relative">
              <User className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
              <Input
                id="register-name"
                value={name}
                onChange={(event) => setName(event.target.value)}
                placeholder="Nguyễn Minh Anh"
                className="pl-9"
                autoComplete="name"
                required
              />
            </div>
          </div>

          <div className="space-y-2">
            <Label htmlFor="register-email">Email</Label>
            <div className="relative">
              <Mail className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
              <Input
                id="register-email"
                type="email"
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                placeholder="ban@email.com"
                className="pl-9"
                autoComplete="email"
                required
              />
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-2">
              <Label htmlFor="register-password">Mật khẩu</Label>
              <div className="relative">
                <Lock className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
                <Input
                  id="register-password"
                  type={showPassword ? "text" : "password"}
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                  placeholder="Ít nhất 6 ký tự"
                  className="pl-9 pr-9"
                  autoComplete="new-password"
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

            <div className="space-y-2">
              <Label htmlFor="register-confirm">Xác nhận mật khẩu</Label>
              <Input
                id="register-confirm"
                type={showPassword ? "text" : "password"}
                value={confirm}
                onChange={(event) => setConfirm(event.target.value)}
                placeholder="Nhập lại mật khẩu"
                autoComplete="new-password"
                required
              />
            </div>
          </div>

          <div className="space-y-2">
            <Label htmlFor="register-income">Thu nhập hàng tháng</Label>
            <Select value={income} onValueChange={setIncome}>
              <SelectTrigger id="register-income">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {INCOME_OPTIONS.map((option) => (
                  <SelectItem key={option.value} value={option.value}>
                    {option.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            <p className="text-[11px] text-muted-foreground">
              Dùng để tính quỹ an toàn và điểm an toàn khi mua sắm.
            </p>
          </div>

          <label className="flex items-start gap-2.5 text-xs leading-relaxed text-muted-foreground">
            <input
              type="checkbox"
              checked={agreed}
              onChange={(event) => setAgreed(event.target.checked)}
              className="mt-0.5 h-4 w-4 rounded border-border text-brand-600 focus:ring-brand-500"
            />
            {USE_MOCK_API
              ? "Tôi hiểu đây là bản demo, dữ liệu chỉ lưu trên trình duyệt và không phải lời khuyên đầu tư."
              : "Tôi đồng ý lưu dữ liệu tài chính của mình trên máy chủ FinPilot và hiểu đây không phải lời khuyên đầu tư."}
          </label>

          {error && (
            <div className="flex items-start gap-2 rounded-xl bg-rose-50 px-3 py-2.5 text-xs text-rose-700">
              <CircleAlert className="mt-0.5 h-3.5 w-3.5 shrink-0" />
              {error}
            </div>
          )}

          <Button type="submit" className="w-full" size="lg" disabled={loading}>
            {loading ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
            Tạo tài khoản
            {!loading && <ArrowRight className="h-4 w-4" />}
          </Button>
        </form>

        <p className="mt-6 text-center text-sm text-muted-foreground">
          Đã có tài khoản?{" "}
          <Link href="/login" className="font-medium text-brand-600 hover:text-brand-700">
            Đăng nhập
          </Link>
        </p>
      </div>
    </AuthLayout>
  );
}
