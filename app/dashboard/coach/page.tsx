"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import {
  ArrowUp,
  BookOpen,
  Download,
  History,
  RotateCcw,
  Sparkles,
  TrendingUp,
  Wallet,
} from "lucide-react";
import { toast } from "sonner";
import type { ChatMessage, DataQuality, ToolCallLog } from "@/types";
import { useFinance } from "@/components/providers/finance-provider";
import { PageHeader } from "@/components/shared/page-header";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { Badge } from "@/components/ui/badge";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Textarea } from "@/components/ui/textarea";
import { EvidencePanel } from "@/components/coach/evidence-panel";
import { coachService } from "@/services/coach.service";
import { insightsService } from "@/services/insights.service";
import { USE_MOCK_API } from "@/services/api";
import { buildOverview } from "@/lib/finance";
import { formatCurrency, formatPercent, formatTime, initials } from "@/lib/format";
import { cn } from "@/lib/utils";

function exportConversationMarkdown(messages: ChatMessage[]): string {
  const lines = [
    "# Báo cáo căn cứ tài chính – FinPilot Coach",
    `Ngày xuất: ${new Date().toISOString()}`,
    "",
    "> Lưu ý: Mọi thông tin mang tính tham khảo, không phải lời khuyên đầu tư.",
    "",
  ];
  for (const msg of messages) {
    lines.push(`## ${msg.role === "user" ? "Người dùng" : "FinPilot Coach"} (${msg.createdAt})`);
    lines.push(msg.content);
    if (msg.caveats?.length) {
      lines.push("", "**Lưu ý dữ liệu:**");
      for (const c of msg.caveats) lines.push(`- ${c}`);
    }
    if (msg.evidence?.length) {
      lines.push("", "**Căn cứ số liệu:**");
      for (const ev of msg.evidence) {
        lines.push(
          `- **${ev.label}**: \`${ev.value} ${ev.unit}\` | Công thức: \`${ev.formula}\` | Phiên bản: \`${ev.methodVersion}\` | Ngày: \`${ev.asOf}\` | Độ tin cậy: \`${ev.confidence}\``,
        );
      }
    }
    lines.push("");
  }
  return lines.join("\n");
}

export default function CoachPage() {
  const { snapshot } = useFinance();
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [sessionId, setSessionId] = useState("");
  const [input, setInput] = useState("");
  const [typing, setTyping] = useState(false);
  const [quality, setQuality] = useState<DataQuality | null>(null);
  const [auditOpen, setAuditOpen] = useState(false);
  const [toolCalls, setToolCalls] = useState<ToolCallLog[]>([]);
  const startedRef = useRef(false);
  const endRef = useRef<HTMLDivElement>(null);

  const overview = useMemo(
    () =>
      snapshot
        ? buildOverview(snapshot.profile, snapshot.balance, snapshot.transactions, snapshot.goals)
        : null,
    [snapshot],
  );

  useEffect(() => {
    if (!snapshot || startedRef.current) return;
    startedRef.current = true;
    void coachService
      .startConversation(snapshot)
      .then((bundle) => {
        setSessionId(bundle.sessionId);
        setMessages(bundle.messages);
      })
      .catch((cause) => {
        toast.error(cause instanceof Error ? cause.message : "Không mở được cuộc trò chuyện.");
      });
    void insightsService
      .getInsights(snapshot)
      .then((ins) => setQuality(ins.dataQuality))
      .catch(() => { });
  }, [snapshot]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, typing]);

  if (!snapshot || !overview) return null;

  const send = async (text: string) => {
    const content = text.trim();
    if (!content || typing) return;

    const userMessage: ChatMessage = {
      id: `msg-user-${Date.now()}`,
      role: "user",
      content,
      createdAt: new Date().toISOString(),
    };
    setMessages((previous) => [...previous, userMessage]);
    setInput("");
    setTyping(true);

    try {
      if (!sessionId) throw new Error("Cuộc trò chuyện chưa sẵn sàng, thử lại sau giây lát.");
      const message = await coachService.send(sessionId, content, snapshot);
      setMessages((previous) => [...previous, message]);
    } catch (cause) {
      toast.error(cause instanceof Error ? cause.message : "Coach đang bận, thử lại sau.");
    } finally {
      setTyping(false);
    }
  };

  const handleKeyDown = (event: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      void send(input);
    }
  };

  const lastMessage = messages[messages.length - 1];
  const suggestions =
    (!typing && lastMessage?.role === "assistant" ? lastMessage.suggestions : []) ?? [];

  const resetConversation = async () => {
    setTyping(true);
    try {
      const bundle = await coachService.reset(snapshot);
      setSessionId(bundle.sessionId);
      setMessages(bundle.messages);
      setInput("");
      toast.success("Đã bắt đầu cuộc trò chuyện mới.");
    } catch (cause) {
      toast.error(cause instanceof Error ? cause.message : "Không tạo được cuộc trò chuyện mới.");
    } finally {
      setTyping(false);
    }
  };

  const handleExport = () => {
    const md = exportConversationMarkdown(messages);
    const blob = new Blob([md], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `finpilot-evidence-report-${new Date().toISOString().slice(0, 10)}.md`;
    a.click();
    URL.revokeObjectURL(url);
    toast.success("Đã xuất báo cáo căn cứ (.md).");
  };

  const openAuditLog = async () => {
    setAuditOpen(true);
    if (!USE_MOCK_API && sessionId && sessionId !== "local") {
      try {
        const logs = await coachService.listToolCalls(sessionId);
        setToolCalls(logs);
      } catch {
        setToolCalls([]);
      }
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Evidence-First AI Coach"
        title="Trò chuyện với Coach"
        description={
          USE_MOCK_API
              ? "Mọi con số đều đi kèm công thức và nguồn dữ liệu demo cục bộ – không có số liệu bịa đặt."
              : "Coach dùng mô hình 2 bước + Verifier trên máy chủ FinPilot: mọi con số đều truy vết về công cụ và giao dịch."
        }
        actions={
          <div className="flex flex-wrap gap-2">
            <Button variant="outline" size="sm" onClick={handleExport} disabled={messages.length === 0}>
              <Download className="h-4 w-4" />
              Xuất báo cáo
            </Button>
            {!USE_MOCK_API && (
              <Button variant="outline" size="sm" onClick={() => void openAuditLog()}>
                <History className="h-4 w-4" />
                Nhật ký tool
              </Button>
            )}
            <Button variant="outline" size="sm" onClick={() => void resetConversation()}>
              <RotateCcw className="h-4 w-4" />
              Cuộc trò chuyện mới
            </Button>
          </div>
        }
      />

      <div className="grid gap-5 xl:grid-cols-[1fr_320px]">
          <Card className="flex h-[680px] flex-col overflow-hidden">
            <div className="flex items-center justify-between gap-3 border-b border-border/60 px-5 py-3.5">
              <div className="flex items-center gap-3">
                <span className="relative grid h-10 w-10 place-items-center rounded-xl bg-gradient-to-br from-brand-500 to-brand-700 text-white">
                  <Sparkles className="h-5 w-5" />
                  <span className="absolute -bottom-0.5 -right-0.5 h-3 w-3 rounded-full border-2 border-white bg-emerald-500" />
                </span>
                <div>
                  <p className="text-sm font-semibold text-navy-900">FinPilot Coach</p>
                  <p className="text-[11px] text-muted-foreground">
                    Evidence Verifier · 0 số liệu mồ côi
                  </p>
                </div>
              </div>
              <span className="rounded-full bg-brand-50 px-2.5 py-1 text-[10px] font-medium text-brand-700">
                {USE_MOCK_API ? "Dữ liệu demo" : "Dữ liệu máy chủ"}
              </span>
            </div>

            <div className="scrollbar-slim flex-1 space-y-5 overflow-y-auto bg-gradient-to-b from-slate-50/70 to-white px-4 py-5 sm:px-5">
              {messages.map((message) => (
              <div
                key={message.id}
                className={cn(
                  "flex items-start gap-2.5",
                  message.role === "user" ? "justify-end" : "justify-start",
                )}
              >
                {message.role === "assistant" && (
                  <span className="mt-1 grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-brand-600 text-white">
                    <Sparkles className="h-4 w-4" />
                  </span>
                )}
                <div
                  className={cn(
                    "max-w-[88%] sm:max-w-[82%]",
                    message.role === "user" && "text-right",
                  )}
                >
                  <div
                    className={cn(
                      "whitespace-pre-line rounded-2xl px-4 py-3 text-sm leading-relaxed shadow-sm",
                      message.role === "user"
                        ? "rounded-br-md bg-brand-600 text-white"
                        : "rounded-bl-md border border-border/70 bg-white text-navy-800",
                    )}
                  >
                    {message.content.trim() ||
                      (message.role === "assistant"
                        ? "Mình chưa thể tạo câu trả lời có số liệu đã kiểm chứng cho câu hỏi này. Bạn hãy thử hỏi cụ thể hơn hoặc cập nhật thu nhập và giao dịch gần đây."
                        : message.content)}
                  </div>
                  {message.role === "assistant" && (
                    <EvidencePanel
                      evidence={message.evidence}
                      caveats={message.caveats}
                      verification={message.verification}
                      mode={message.mode}
                    />
                  )}
                  <p className="mt-1 px-1 text-[10px] text-muted-foreground">
                    {formatTime(message.createdAt)}
                  </p>
                </div>
                {message.role === "user" && (
                  <Avatar className="mt-1 h-8 w-8 shrink-0">
                    <AvatarFallback className="bg-navy-900 text-[10px] text-white">
                      {initials(snapshot.profile.name)}
                    </AvatarFallback>
                  </Avatar>
                )}
              </div>
            ))}

            {typing && (
              <div className="flex items-end gap-2.5">
                <span className="mb-4 grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-brand-600 text-white">
                  <Sparkles className="h-4 w-4" />
                </span>
                <div className="rounded-2xl rounded-bl-md border border-border/70 bg-white px-4 py-3.5 shadow-sm">
                  <div className="flex items-center gap-1">
                    {[0, 1, 2].map((index) => (
                      <span
                        key={index}
                        className="h-1.5 w-1.5 animate-bounce rounded-full bg-brand-400"
                        style={{ animationDelay: `${index * 120}ms` }}
                      />
                    ))}
                  </div>
                </div>
              </div>
            )}
            <div ref={endRef} />
          </div>

          {suggestions.length > 0 && (
            <div className="flex flex-wrap gap-2 border-t border-border/60 px-4 py-3 sm:px-5">
              {suggestions.map((suggestion) => (
                <button
                  key={suggestion}
                  type="button"
                  onClick={() => void send(suggestion)}
                  className="rounded-full border border-border bg-white px-3 py-1.5 text-xs text-navy-700 transition-colors hover:border-brand-300 hover:bg-brand-50 hover:text-brand-700"
                >
                  {suggestion}
                </button>
              ))}
            </div>
          )}

          <div className="border-t border-border/60 bg-white p-3 sm:p-4">
            <div className="flex items-end gap-2">
              <Textarea
                value={input}
                onChange={(event) => setInput(event.target.value)}
                onKeyDown={handleKeyDown}
                placeholder="Hỏi Coach về chi tiêu, tiết kiệm hoặc một món đồ…"
                rows={1}
                className="min-h-[44px] resize-none py-3"
                aria-label="Nhập câu hỏi cho Coach"
              />
              <Button
                size="icon"
                className="h-11 w-11 shrink-0"
                onClick={() => void send(input)}
                disabled={!input.trim() || typing}
                aria-label="Gửi tin nhắn"
              >
                <ArrowUp className="h-4 w-4" />
              </Button>
            </div>
            <p className="mt-2 text-center text-[10px] text-muted-foreground">
              Gợi ý tham khảo từ dữ liệu cá nhân – không phải lời khuyên đầu tư. Bấm &quot;Xem căn cứ&quot; dưới mỗi câu trả lời để kiểm tra công thức & nguồn.
            </p>
          </div>
        </Card>

        <div className="space-y-4">
          <Card>
            <CardContent className="p-5">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Wallet className="h-4 w-4 text-brand-600" />
                  <p className="text-sm font-semibold text-navy-900">Dữ liệu Coach đang dùng</p>
                </div>
                {quality && (
                  <Badge variant="outline" className="text-[10px]">
                    {quality.score}/100
                  </Badge>
                )}
              </div>
              <div className="mt-4 space-y-3">
                {[
                  { label: "Số dư khả dụng", value: formatCurrency(overview.balance) },
                  { label: "Thu nhập tháng", value: formatCurrency(overview.monthlyIncome) },
                  { label: "Chi tiêu tháng", value: formatCurrency(overview.monthlyExpense) },
                  { label: "Tỷ lệ tiết kiệm", value: formatPercent(overview.savingsRate) },
                  { label: "Có thể chi an toàn", value: formatCurrency(overview.safeToSpend) },
                ].map((row) => (
                  <div key={row.label} className="flex items-center justify-between gap-3 text-xs">
                    <span className="text-muted-foreground">{row.label}</span>
                    <span className="num font-semibold text-navy-800">{row.value}</span>
                  </div>
                ))}
              </div>
              <div className="mt-4 rounded-xl bg-brand-50/70 p-3">
                <p className="flex items-center gap-1.5 text-[11px] font-medium text-brand-800">
                  <TrendingUp className="h-3.5 w-3.5" />
                  Danh mục chi lớn nhất
                </p>
                <p className="mt-1 text-xs text-brand-700">
                  {overview.spendingByCategory[0]
                    ? `${overview.spendingByCategory[0].label} · ${formatCurrency(
                        overview.spendingByCategory[0].amount,
                      )} (${formatPercent(overview.spendingByCategory[0].share)})`
                    : "Chưa có dữ liệu chi tiêu"}
                </p>
              </div>
              <Button variant="outline" size="sm" className="mt-3 w-full" asChild>
                <Link href="/dashboard/methodology">
                  <BookOpen className="h-3.5 w-3.5" />
                  Phương pháp & Độ tin cậy
                </Link>
              </Button>
            </CardContent>
          </Card>

          <Card>
            <CardContent className="p-5">
              <p className="text-sm font-semibold text-navy-900">Câu hỏi gợi ý</p>
              <div className="mt-3 space-y-2">
                {coachService.starters.slice(1).map((starter) => (
                  <button
                    key={starter}
                    type="button"
                    onClick={() => void send(starter)}
                    className="w-full rounded-xl border border-border bg-white px-3 py-2.5 text-left text-xs text-navy-700 transition-colors hover:border-brand-300 hover:bg-brand-50/50"
                  >
                    {starter}
                  </button>
                ))}
              </div>
            </CardContent>
          </Card>
        </div>
      </div>

      <Dialog open={auditOpen} onOpenChange={setAuditOpen}>
        <DialogContent className="max-h-[80vh] max-w-2xl overflow-y-auto">
          <DialogHeader>
            <DialogTitle>Nhật ký kiểm toán công cụ (Tool Calls)</DialogTitle>
            <DialogDescription>
              Toàn bộ công cụ backend đã chạy trong phiên trò chuyện này.
            </DialogDescription>
          </DialogHeader>
          {toolCalls.length === 0 ? (
            <p className="py-6 text-center text-sm text-muted-foreground">
              Chưa có tool call nào được ghi nhận.
            </p>
          ) : (
            <div className="space-y-3 text-xs">
              {toolCalls.map((call) => (
                <div key={call.id} className="rounded-xl border border-border bg-slate-50 p-3">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-navy-900">{call.toolName}</span>
                    <span className="text-[11px] text-muted-foreground">
                      {call.durationMs} ms · {call.evidenceIds.length} evidence
                    </span>
                  </div>
                  <p className="mt-1 text-[11px] text-muted-foreground">
                    Tham số: <code>{JSON.stringify(call.argsJson)}</code>
                  </p>
                  {call.truncated && (
                    <p className="mt-1 text-[10px] text-amber-700">Kết quả đã được cắt gọn khi lưu.</p>
                  )}
                </div>
              ))}
            </div>
          )}
        </DialogContent>
      </Dialog>
    </div>
            );
}
