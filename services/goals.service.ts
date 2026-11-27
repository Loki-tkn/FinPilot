import type { FinanceSnapshot, Goal, GoalInput } from "@/types";
import { apiRequest, mockDelay, USE_MOCK_API } from "./api";
import { commitDb, createId } from "@/mocks/store";

export const goalsService = {
  async create(input: GoalInput): Promise<FinanceSnapshot> {
    if (!USE_MOCK_API) {
      return apiRequest<FinanceSnapshot>("/goals", {
        method: "POST",
        body: JSON.stringify(input),
      });
    }

    return mockDelay(
      commitDb((db) => {
        const goal: Goal = { ...input, id: createId("goal") };
        db.goals.push(goal);
      }),
      300,
    );
  },

  async update(id: string, input: GoalInput): Promise<FinanceSnapshot> {
    if (!USE_MOCK_API) {
      return apiRequest<FinanceSnapshot>(`/goals/${id}`, {
        method: "PUT",
        body: JSON.stringify(input),
      });
    }

    return mockDelay(
      commitDb((db) => {
        const index = db.goals.findIndex((goal) => goal.id === id);
        if (index === -1) throw new Error("Không tìm thấy mục tiêu cần sửa.");
        db.goals[index] = { ...input, id };
      }),
      300,
    );
  },

  async remove(id: string): Promise<FinanceSnapshot> {
    if (!USE_MOCK_API) {
      return apiRequest<FinanceSnapshot>(`/goals/${id}?confirm=true`, { method: "DELETE" });
    }

    return mockDelay(
      commitDb((db) => {
        db.goals = db.goals.filter((goal) => goal.id !== id);
      }),
      280,
    );
  },

  async contribute(id: string, amount: number): Promise<FinanceSnapshot> {
    if (!USE_MOCK_API) {
      return apiRequest<FinanceSnapshot>(`/goals/${id}/contributions`, {
        method: "POST",
        body: JSON.stringify({ amount }),
      });
    }

    if (amount <= 0) throw new Error("Số tiền góp phải lớn hơn 0.");
    return mockDelay(
      commitDb((db) => {
        const goal = db.goals.find((item) => item.id === id);
        if (!goal) throw new Error("Không tìm thấy mục tiêu.");
        if (amount > db.balance) throw new Error("Số dư không đủ để thực hiện giao dịch này.");
        const remaining = Math.max(0, goal.targetAmount - goal.savedAmount);
        if (amount > remaining) throw new Error("Số tiền góp vượt quá phần còn thiếu.");
        goal.savedAmount = Math.min(goal.targetAmount, goal.savedAmount + amount);
        db.balance -= amount;
      }),
      340,
    );
  },
};
