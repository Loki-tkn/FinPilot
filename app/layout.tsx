import type { Metadata } from "next";
import "./globals.css";
import { Toaster } from "@/components/ui/sonner";

export const metadata: Metadata = {
  title: {
    default: "FinPilot – Trợ lý tài chính cá nhân thông minh",
    template: "%s · FinPilot",
  },
  description:
    "FinPilot giúp bạn theo dõi dòng tiền, lập mục tiêu tiết kiệm và quyết định mua sắm thông minh với trợ lý AI.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="vi">
      <body>
        {children}
        <Toaster />
      </body>
    </html>
  );
}
