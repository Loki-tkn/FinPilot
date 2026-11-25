import type { FinanceSnapshot, UserProfile, UserSettings } from "@/types";
import { apiRequest, mockDelay, USE_MOCK_API } from "./api";
import { commitDb } from "@/mocks/store";

export interface ProfileUpdateInput {
  name?: string;
  email?: string;
  phone?: string;
  city?: string;
  jobTitle?: string;
  monthlyIncome?: number;
  settings?: Partial<UserSettings>;
}

export const profileService = {
  async update(input: ProfileUpdateInput): Promise<FinanceSnapshot> {
    if (!USE_MOCK_API) {
      return apiRequest<FinanceSnapshot>("/profile", {
        method: "PATCH",
        body: JSON.stringify(input),
      });
    }

    return mockDelay(
      commitDb((db) => {
        const { settings, ...rest } = input;
        db.profile = {
          ...db.profile,
          ...rest,
          settings: settings ? { ...db.profile.settings, ...settings } : db.profile.settings,
        } satisfies UserProfile;
      }),
      300,
    );
  },
};
