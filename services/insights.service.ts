import type { FinanceInsights, FinanceSnapshot, Methodology, Product, WhatIfInput, WhatIfResult } from "@/types";
import {
  buildClientInsights,
  CLIENT_METHODOLOGY,
  runClientWhatIf,
} from "@/lib/finance-insights";
import { apiRequest, mockDelay, USE_MOCK_API } from "./api";

export const insightsService = {
  async getMethodology(): Promise<Methodology> {
    if (USE_MOCK_API) {
      return mockDelay(CLIENT_METHODOLOGY, 100);
    }
    return apiRequest<Methodology>("/methodology");
  },

  async getInsights(snapshot: FinanceSnapshot): Promise<FinanceInsights> {
    if (USE_MOCK_API) {
      return mockDelay(buildClientInsights(snapshot), 150);
    }
    return apiRequest<FinanceInsights>("/finance/insights");
  },

  async runWhatIf(
    snapshot: FinanceSnapshot,
    input: WhatIfInput,
    product?: Product | null,
  ): Promise<WhatIfResult> {
    if (USE_MOCK_API) {
      return mockDelay(runClientWhatIf(snapshot, input, product), 120);
    }
    return apiRequest<WhatIfResult>("/purchase/whatif", {
      method: "POST",
      body: JSON.stringify(input),
    });
  },
};
