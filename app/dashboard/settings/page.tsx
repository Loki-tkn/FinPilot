"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  BellRing,
  Database,
  Loader2,
  LogOut,
  Save,
  ShieldCheck,
  SlidersHorizontal,
  User,
} from "lucide-react";
import { toast } from "sonner";
import { useFinance } from "@/components/providers/finance-provider";
import { PageHeader } from "@/components/shared/page-header";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { Badge } from "@/components/ui/badge";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { ConfirmDialog } from "@/components/shared/confirm-dialog";
import { authService } from "@/services/auth.service";
import { USE_MOCK_API } from "@/services/api";
import type { AuthSession } from "@/types";
import { formatCurrency, formatDate, initials } from "@/lib/format";
import { getAverageMonthly } from "@/lib/finance";

export default function SettingsPage() {
  const router = useRouter();
  const { snapshot, saveProfile, resetDemoData } = useFinance();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [city, setCity] = useState("");
  const [jobTitle, setJobTitle] = useState("");
  const [income, setIncome] = useState("");
  const [bufferMonths, setBufferMonths] = useState("3");
  const [savingsTarget, setSavingsTarget] = useState("30");
  const [notifyBudget, setNotifyBudget] = useState(true);
  const [notifyDigest, setNotifyDigest] = useState(true);
  const [notifyGoals, setNotifyGoals] = useState(false);
  const [hiddenBalance, setHiddenBalance] = useState(false);
  const [saving, setSaving] = useState(false);
  const [resetOpen, setResetOpen] = useState(false);
  const [resetting, setResetting] = useState(false);
  const [session, setSession] = useState<AuthSession | null>(null);

  useEffect(() => {
    setSession(authService.getSession());
  }, []);

  useEffect(() => {
    if (!snapshot) return;
    setName(snapshot.profile.name);
    setEmail(snapshot.profile.email);
    setPhone(snapshot.profile.phone);
    setCity(snapshot.profile.city);
    setJobTitle(snapshot.profile.jobTitle);
    setIncome(String(snapshot.profile.monthlyIncome));
    setBufferMonths(String(snapshot.profile.settings.safetyBufferMonths));
    setSavingsTarget(String(snapshot.profile.settings.savingsTargetPercent));
    setNotifyBudget(snapshot.profile.settings.notifyBudgetAlerts);
    setNotifyDigest(snapshot.profile.settings.notifyWeeklyDigest);
    setNotifyGoals(snapshot.profile.settings.notifyGoalMilestones);
    setHiddenBalance(snapshot.profile.settings.hiddenBalance);
  }, [snapshot]);

  if (!snapshot) return null;

  const average = getAverageMonthly(snapshot.transactions);
  const bufferAmount = average.expense * Number(bufferMonths || 0);

  const handleSave = async () => {
    if (name.trim().length < 2) {
      toast.error("Vui lòng nhập họ tên.");
      return;
    }
    if (!email.includes("@")) {
      toast.error("Email không hợp lệ.");
      return;
    }
    const monthlyIncome = Number(income.replace(/[^\d]/g, ""));
    if (!monthlyIncome || monthlyIncome <= 0) {
      toast.error("Thu nhập hàng tháng phải lớn hơn 0.");
      return;
    }
    const target = Number(savingsTarget);
    if (Number.isNaN(target) || target < 0 || target > 90) {
      toast.error("Mục tiêu tiết kiệm phải trong khoảng 0 – 90%.");
      return;
    }

    setSaving(true);
    try {
      await saveProfile({
        name: name.trim(),
        email: email.trim(),
        phone: phone.trim(),
        city: city.trim(),
        jobTitle: jobTitle.trim(),
        monthlyIncome,
        settings: {
          safetyBufferMonths: Number(bufferMonths),
          savingsTargetPercent: target,
          notifyBudgetAlerts: notifyBudget,
          notifyWeeklyDigest: notifyDigest,
          notifyGoalMilestones: notifyGoals,
          hiddenBalance,
        },
      });
      toast.success("Đã lưu thay đổi.");
    } catch (cause) {
      toast.error(cause instanceof Error ? cause.message : "Không lưu được thay đổi.");
    } finally {
      setSaving(false);
    }
  };

  const handleReset = async () => {
    setResetting(true);
    try {
      await resetDemoData();
      toast.success("Đã khôi phục dữ liệu demo ban đầu.");
      setResetOpen(false);
    } catch (cause) {
      toast.error(cause instanceof Error ? cause.message : "Không thể khôi phục dữ liệu.");
    } finally {
      setResetting(false);
    }
  };

  const handleSignOut = () => {
    authService.signOut();
    router.push("/login");
  };

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Tài khoản"
        title="Cài đặt"
        description="Quản lý thông tin cá nhân, quỹ an toàn và cách FinPilot nhắc bạn giữ kế hoạch."
        actions={
          <Button onClick={() => void handleSave()} disabled={saving}>
            {saving ? <Loader2 className="h-4 w-4 animate-spin" /> : <Save className="h-4 w-4" />}
            Lưu thay đổi
          </Button>
        }
      />

      <Tabs defaultValue="profile">
        <TabsList className="h-auto flex-wrap justify-start gap-1 bg-muted/70 p-1">
          <TabsTrigger value="profile">
            <User className="h-4 w-4" />
            Hồ sơ
          </TabsTrigger>
          <TabsTrigger value="financial">
            <SlidersHorizontal className="h-4 w-4" />
            Tài chính
          </TabsTrigger>
          <TabsTrigger value="notifications">
            <BellRing className="h-4 w-4" />
            Thông báo
          </TabsTrigger>
          <TabsTrigger value="data">
            <Database className="h-4 w-4" />
            Dữ liệu demo
          </TabsTrigger>
        </TabsList>

        <TabsContent value="profile">
          <div className="grid gap-5 lg:grid-cols-[1fr_320px]">
            <Card>
              <CardHeader>
                <CardTitle>Thông tin cá nhân</CardTitle>
                <CardDescription>Dùng để hiển thị trong ứng dụng và báo cáo.</CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="grid gap-4 sm:grid-cols-2">
                  <div className="space-y-2">
                    <Label htmlFor="settings-name">Họ và tên</Label>
                    <Input id="settings-name" value={name} onChange={(event) => setName(event.target.value)} />
                  </div>
                  <div className="space-y-2">
                    <Label htmlFor="settings-email">Email</Label>
                    <Input
                      id="settings-email"
                      type="email"
                      value={email}
                      onChange={(event) => setEmail(event.target.value)}
                    />
                  </div>
                  <div className="space-y-2">
                    <Label htmlFor="settings-phone">Số điện thoại</Label>
                    <Input
                      id="settings-phone"
                      value={phone}
                      onChange={(event) => setPhone(event.target.value)}
                    />
                  </div>
                  <div className="space-y-2">
                    <Label htmlFor="settings-city">Thành phố</Label>
                    <Input id="settings-city" value={city} onChange={(event) => setCity(event.target.value)} />
                  </div>
                  <div className="space-y-2">
                    <Label htmlFor="settings-job">Công việc</Label>
                    <Input
                      id="settings-job"
                      value={jobTitle}
                      onChange={(event) => setJobTitle(event.target.value)}
                    />
                  </div>
                  <div className="space-y-2">
                    <Label htmlFor="settings-income">Thu nhập hàng tháng (₫)</Label>
                    <Input
                      id="settings-income"
                      value={income ? new Intl.NumberFormat("vi-VN").format(Number(income)) : ""}
                      onChange={(event) => setIncome(event.target.value.replace(/[^\d]/g, ""))}
                      inputMode="numeric"
                      className="num"
                    />
                  </div>
                </div>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Tài khoản</CardTitle>
                <CardDescription>Thông tin phiên đăng nhập demo</CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="flex items-center gap-3">
                  <Avatar className="h-14 w-14">
                    <AvatarFallback className="bg-brand-100 text-base text-brand-700">
                      {initials(snapshot.profile.name)}
                    </AvatarFallback>
                  </Avatar>
                  <div className="min-w-0">
                    <p className="truncate text-sm font-semibold text-navy-900">
                      {snapshot.profile.name}
                    </p>
                    <p className="truncate text-xs text-muted-foreground">{snapshot.profile.email}</p>
                    <Badge variant="default" className="mt-1.5">
                      Gói {snapshot.profile.plan}
                    </Badge>
                  </div>
                </div>
                <div className="space-y-2 rounded-xl bg-muted/50 p-3 text-xs">
                  <div className="flex justify-between gap-2">
                    <span className="text-muted-foreground">Tham gia</span>
                    <span className="font-medium text-navy-800">{formatDate(snapshot.profile.joinedAt)}</span>
                  </div>
                  <div className="flex justify-between gap-2">
                    <span className="text-muted-foreground">Phiên đăng nhập</span>
                    <span className="font-medium text-navy-800">
                      {session?.isDemo ? "Tài khoản demo" : "Tài khoản thử nghiệm"}
                    </span>
                  </div>
                  <div className="flex justify-between gap-2">
                    <span className="text-muted-foreground">Lưu trữ</span>
                    <span className="font-medium text-navy-800">
                      {USE_MOCK_API ? "Trình duyệt này" : "Máy chủ FinPilot"}
                    </span>
                  </div>
                </div>
                <Button variant="outline" className="w-full" onClick={handleSignOut}>
                  <LogOut className="h-4 w-4" />
                  Đăng xuất
                </Button>
              </CardContent>
            </Card>
          </div>
        </TabsContent>

        <TabsContent value="financial">
          <div className="grid gap-5 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Quỹ an toàn</CardTitle>
                <CardDescription>
                  Số tháng chi phí bạn muốn giữ lại trước khi chi cho việc khác.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="space-y-2">
                  <Label>Số tháng quỹ an toàn</Label>
                  <Select value={bufferMonths} onValueChange={setBufferMonths}>
                    <SelectTrigger>
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      {[1, 2, 3, 4, 5, 6].map((month) => (
                        <SelectItem key={month} value={String(month)}>
                          {month} tháng chi phí
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>
                <div className="rounded-xl border border-brand-100 bg-brand-50/60 p-4">
                  <p className="text-xs text-brand-700">Quỹ an toàn đề xuất</p>
                  <p className="num mt-1 text-xl font-semibold text-navy-900">
                    {formatCurrency(bufferAmount)}
                  </p>
                  <p className="mt-1 text-[11px] text-brand-700">
                    Dựa trên chi tiêu trung bình {formatCurrency(average.expense)}/tháng của bạn.
                  </p>
                </div>
                <div className="flex items-start gap-2 rounded-lg bg-muted/60 px-3 py-2 text-[11px] leading-relaxed text-muted-foreground">
                  <ShieldCheck className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                  Quỹ an toàn được dùng để tính số tiền bạn có thể chi an toàn và kết quả BUY / WAIT /
                  AVOID.
                </div>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Thói quen tiết kiệm</CardTitle>
                <CardDescription>Mục tiêu tỷ lệ thu nhập bạn muốn giữ lại mỗi tháng.</CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="space-y-2">
                  <Label htmlFor="settings-target">Mục tiêu tiết kiệm (%)</Label>
                  <Input
                    id="settings-target"
                    value={savingsTarget}
                    onChange={(event) => setSavingsTarget(event.target.value.replace(/[^\d]/g, ""))}
                    inputMode="numeric"
                    className="num"
                  />
                </div>
                <div className="space-y-2">
                  <Label>Hiển thị số dư</Label>
                  <div className="flex items-center justify-between rounded-xl border border-border p-3.5">
                    <div className="pr-4">
                      <p className="text-sm font-medium text-navy-800">Ẩn số dư trên dashboard</p>
                      <p className="mt-0.5 text-xs text-muted-foreground">
                        Hữu ích khi mở ứng dụng ở nơi công cộng.
                      </p>
                    </div>
                    <Switch checked={hiddenBalance} onCheckedChange={setHiddenBalance} />
                  </div>
                </div>
              </CardContent>
            </Card>
          </div>
        </TabsContent>

        <TabsContent value="notifications">
          <Card>
            <CardHeader>
              <CardTitle>Thông báo</CardTitle>
              <CardDescription>Chọn loại nhắc nhở bạn muốn nhận trong bản demo.</CardDescription>
            </CardHeader>
            <CardContent className="divide-y divide-border/60">
              {[
                {
                  title: "Cảnh báo vượt ngân sách",
                  description: "Khi một danh mục chi tiêu vượt 35% tổng chi trong tháng.",
                  checked: notifyBudget,
                  onChange: setNotifyBudget,
                },
                {
                  title: "Tóm tắt hàng tuần",
                  description: "Nhận tổng quan thu chi và gợi ý tiết kiệm mỗi sáng thứ Hai.",
                  checked: notifyDigest,
                  onChange: setNotifyDigest,
                },
                {
                  title: "Cột mốc mục tiêu",
                  description: "Chúc mừng khi mục tiêu đạt 50%, 75% và 100%.",
                  checked: notifyGoals,
                  onChange: setNotifyGoals,
                },
              ].map((item) => (
                <div key={item.title} className="flex items-center justify-between gap-4 py-4 first:pt-0 last:pb-0">
                  <div>
                    <p className="text-sm font-medium text-navy-900">{item.title}</p>
                    <p className="mt-0.5 text-xs text-muted-foreground">{item.description}</p>
                  </div>
                  <Switch checked={item.checked} onCheckedChange={item.onChange} />
                </div>
              ))}
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="data">
          <div className="grid gap-5 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Dữ liệu demo</CardTitle>
                <CardDescription>
                  {USE_MOCK_API
                    ? "Mọi giao dịch, mục tiêu và thay đổi được lưu trong trình duyệt của bạn."
                    : "Dữ liệu tài chính của bạn được lưu trên máy chủ FinPilot."}
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="grid grid-cols-2 gap-3">
                  <div className="rounded-xl bg-muted/60 p-3">
                    <p className="text-[10px] uppercase tracking-wide text-muted-foreground">
                      Giao dịch
                    </p>
                    <p className="num mt-1 text-lg font-semibold text-navy-900">
                      {snapshot.transactions.length}
                    </p>
                  </div>
                  <div className="rounded-xl bg-muted/60 p-3">
                    <p className="text-[10px] uppercase tracking-wide text-muted-foreground">
                      Mục tiêu
                    </p>
                    <p className="num mt-1 text-lg font-semibold text-navy-900">
                      {snapshot.goals.length}
                    </p>
                  </div>
                </div>
                <p className="text-xs leading-relaxed text-muted-foreground">
                  {USE_MOCK_API
                    ? "Chưa có backend hay cơ sở dữ liệu thật. Khi kết nối FastAPI, dữ liệu demo này sẽ được thay bằng dữ liệu tài khoản của bạn."
                    : "Dữ liệu được lưu trong PostgreSQL trên máy chủ FinPilot và tách biệt theo từng tài khoản."}
                </p>
                <Button variant="outline" onClick={() => setResetOpen(true)}>
                  Khôi phục dữ liệu demo
                </Button>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Phiên đăng nhập</CardTitle>
                <CardDescription>Đăng xuất khỏi thiết bị này.</CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="rounded-xl bg-muted/60 p-3 text-xs">
                  <p className="font-medium text-navy-800">{session?.email ?? snapshot.profile.email}</p>
                  <p className="mt-1 text-muted-foreground">
                    Đăng nhập lúc{" "}
                    {session ? new Date(session.signedInAt).toLocaleString("vi-VN") : "—"}
                  </p>
                </div>
                <Button variant="outline" onClick={handleSignOut}>
                  <LogOut className="h-4 w-4" />
                  Đăng xuất
                </Button>
              </CardContent>
            </Card>
          </div>
        </TabsContent>
      </Tabs>

      <ConfirmDialog
        open={resetOpen}
        onOpenChange={setResetOpen}
        title="Khôi phục dữ liệu demo?"
        description="Toàn bộ giao dịch, mục tiêu và thay đổi bạn đã thực hiện trong trình duyệt sẽ bị thay bằng dữ liệu mẫu ban đầu."
        confirmLabel="Khôi phục"
        loading={resetting}
        onConfirm={() => void handleReset()}
      />
    </div>
  );
}
