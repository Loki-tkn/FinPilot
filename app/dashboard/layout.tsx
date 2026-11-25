import type { ReactNode } from "react";
import { FinanceProvider } from "@/components/providers/finance-provider";
import { DashboardShell } from "@/components/layout/dashboard-shell";

export default function DashboardLayout({ children }: { children: ReactNode }) {
  return (
    <FinanceProvider>
      <DashboardShell>{children}</DashboardShell>
    </FinanceProvider>
  );
}
