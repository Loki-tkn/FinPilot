import type { FinanceSnapshot } from "@/types";
import { apiRequest, mockDelay, USE_MOCK_API } from "./api";
import { getSnapshot, resetMockDb } from "@/mocks/store";

export const financeService = {
  async getSnapshot(): Promise<FinanceSnapshot> {
    if (USE_MOCK_API) return mockDelay(getSnapshot(), 180);
    return apiRequest<FinanceSnapshot>("/finance/snapshot");
  },

  async resetDemoData(): Promise<FinanceSnapshot> {
    if (USE_MOCK_API) return mockDelay(resetMockDb(), 320);
    return apiRequest<FinanceSnapshot>("/finance/reset", { method: "POST" });
  },
};
