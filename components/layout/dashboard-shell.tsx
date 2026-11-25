"use client";

import { useState, type ReactNode } from "react";
import { Loader2, TriangleAlert } from "lucide-react";
import { Navbar } from "@/components/layout/navbar";
import { SidebarContent } from "@/components/layout/sidebar";
import { Sheet, SheetContent, SheetTitle } from "@/components/ui/sheet";
import { Button } from "@/components/ui/button";
import { useFinance } from "@/components/providers/finance-provider";

export function DashboardShell({ children }: { children: ReactNode }) {
  const { isLoading, error, snapshot, refresh } = useFinance();
  const [sidebarOpen, setSidebarOpen] = useState(false);

  return (
    <div className="min-h-screen bg-[#f5f7fb]">
      <aside className="fixed inset-y-0 left-0 z-40 hidden w-64 lg:block">
        <SidebarContent />
      </aside>

      <div className="lg:pl-64">
        <Navbar onOpenSidebar={() => setSidebarOpen(true)} />
        <main className="mx-auto w-full max-w-[1420px] px-4 py-6 sm:px-6 lg:px-8 lg:py-8">
          {isLoading && (
            <div className="flex flex-col items-center justify-center gap-3 rounded-2xl border border-border bg-white py-24 text-muted-foreground">
              <Loader2 className="h-6 w-6 animate-spin text-brand-500" />
              <p className="text-sm">Đang tải dữ liệu tài chính…</p>
            </div>
          )}

          {!isLoading && error && (
            <div className="mx-auto max-w-lg rounded-2xl border border-rose-100 bg-white p-8 text-center shadow-card">
              <span className="mx-auto mb-4 grid h-12 w-12 place-items-center rounded-2xl bg-rose-50 text-rose-600">
                <TriangleAlert className="h-6 w-6" />
              </span>
              <h2 className="text-lg font-semibold text-navy-900">Không tải được dữ liệu</h2>
              <p className="mt-2 text-sm text-muted-foreground">{error}</p>
              <Button className="mt-5" onClick={() => void refresh()}>
                Thử lại
              </Button>
            </div>
          )}

          {!isLoading && !error && snapshot && children}
        </main>
      </div>

      <Sheet open={sidebarOpen} onOpenChange={setSidebarOpen}>
        <SheetContent side="left" className="w-[86%] max-w-[290px] border-0 bg-navy-950 p-0">
          <SheetTitle className="sr-only">Menu điều hướng</SheetTitle>
          <SidebarContent onNavigate={() => setSidebarOpen(false)} />
        </SheetContent>
      </Sheet>
    </div>
  );
}
