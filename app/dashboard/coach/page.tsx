"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { ArrowUp, RotateCcw, Sparkles, TrendingUp, Wallet } from "lucide-react";
import { toast } from "sonner";
import type { ChatMessage } from "@/types";
import { useFinance } from "@/components/providers/finance-provider";
import { PageHeader } from "@/components/shared/page-header";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { Textarea } from "@/components/ui/textarea";
import { coachService } from "@/services/coach.service";
import { USE_MOCK_API } from "@/services/api";
import { buildOverview } from "@/lib/finance";
import { formatCurrency, formatPercent, formatTime, initials } from "@/lib/format";
import { cn } from "@/lib/utils";

export default function CoachPage() {
  const { snapshot } = useFinance();
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [sessionId, setSessionId] = useState("");
  const [input, setInput] = useState("");
  const [typing, setTyping] = useState(false);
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
    // No cleanup cancellation here: React StrictMode remounts effects in dev and
    // cancelling would discard the first (and only) session response.
    void coachService
      .startConversation(snapshot)
      .then((bundle) => {
        setSessionId(bundle.sessionId);
        setMessages(bundle.messages);
      })
      .catch((cause) => {
        toast.error(cause instanceof Error ? cause.message : "Không mở được cuộc trò chuyện.");
      });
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

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="AI Financial Coach"
        title="Trò chuyện với Coach"
        description={
          USE_MOCK_API
            ? "Coach trả lời dựa trên dữ liệu tài chính demo của bạn – không gọi dịch vụ AI bên ngoài."
            : "Coach dùng Gemini kết hợp dữ liệu tài chính của bạn trên máy chủ FinPilot."
        }
        actions={
          <Button variant="outline" onClick={() => void resetConversation()}>
            <RotateCcw className="h-4 w-4" />
            Cuộc trò chuyện mới
          </Button>
        }
      />

      <div className="grid gap-5 xl:grid-cols-[1fr_320px]">
        <Card className="flex h-[640px] flex-col overflow-hidden">
          <div className="flex items-center justify-between gap-3 border-b border-border/60 px-5 py-3.5">
            <div className="flex items-center gap-3">
              <span className="relative grid h-10 w-10 place-items-center rounded-xl bg-gradient-to-br from-brand-500 to-brand-700 text-white">
                <Sparkles className="h-5 w-5" />
                <span className="absolute -bottom-0.5 -right-0.5 h-3 w-3 rounded-full border-2 border-white bg-emerald-500" />
              </span>
              <div>
                <p className="text-sm font-semibold text-navy-900">FinPilot Coach</p>
                <p className="text-[11px] text-muted-foreground">Trực tuyến · trả lời tức thì</p>
              </div>
            </div>
            <span className="rounded-full bg-brand-50 px-2.5 py-1 text-[10px] font-medium text-brand-700">
              Dữ liệu demo
            </span>
          </div>

          <div className="scrollbar-slim flex-1 space-y-5 overflow-y-auto bg-gradient-to-b from-slate-50/70 to-white px-4 py-5 sm:px-5">
            {messages.map((message) => (
              <div
                key={message.id}
                className={cn(
                  "flex items-end gap-2.5",
                  message.role === "user" ? "justify-end" : "justify-start",
                )}
              >
                {message.role === "assistant" && (
                  <span className="mb-4 grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-brand-600 text-white">
                    <Sparkles className="h-4 w-4" />
                  </span>
                )}
                <div className={cn("max-w-[85%] sm:max-w-[78%]", message.role === "user" && "text-right")}>
                  <div
                    className={cn(
                      "whitespace-pre-line rounded-2xl px-4 py-3 text-sm leading-relaxed shadow-sm",
                      message.role === "user"
                        ? "rounded-br-md bg-brand-600 text-white"
                        : "rounded-bl-md border border-border/70 bg-white text-navy-800",
                    )}
                  >
                    {message.content}
                  </div>
                  <p className="mt-1 px-1 text-[10px] text-muted-foreground">
                    {formatTime(message.createdAt)}
                  </p>
                </div>
                {message.role === "user" && (
                  <Avatar className="mb-4 h-8 w-8 shrink-0">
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
              {USE_MOCK_API
                ? "Enter để gửi · Shift + Enter để xuống dòng. Phản hồi được tạo từ kịch bản mẫu."
                : "Enter để gửi · Shift + Enter để xuống dòng. Coach không truy cập trực tiếp cơ sở dữ liệu."}
            </p>
          </div>
        </Card>

        <div className="space-y-4">
          <Card>
            <CardContent className="p-5">
              <div className="flex items-center gap-2">
                <Wallet className="h-4 w-4 text-brand-600" />
                <p className="text-sm font-semibold text-navy-900">Dữ liệu Coach đang dùng</p>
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
    </div>
  );
}
