import type { Goal } from "@/types";
import { goalProgress, goalRemaining } from "./finance";
import { monthsUntil } from "./format";

export interface GoalOutlook {
  percent: number;
  remaining: number;
  monthsToComplete: number;
  monthsLeft: number;
  onTrack: boolean;
  neededPerMonth: number;
}

export function getGoalOutlook(goal: Goal): GoalOutlook {
  const remaining = goalRemaining(goal);
  const monthsLeft = monthsUntil(goal.deadline);
  const monthsToComplete =
    remaining === 0
      ? 0
      : goal.monthlyContribution > 0
        ? Math.ceil(remaining / goal.monthlyContribution)
        : Number.POSITIVE_INFINITY;

  return {
    percent: goalProgress(goal),
    remaining,
    monthsToComplete,
    monthsLeft,
    onTrack: monthsToComplete <= monthsLeft,
    neededPerMonth: monthsLeft > 0 ? Math.ceil(remaining / monthsLeft) : remaining,
  };
}

export function sortGoalsByDeadline(goals: Goal[]): Goal[] {
  return [...goals].sort(
    (a, b) => new Date(a.deadline).getTime() - new Date(b.deadline).getTime(),
  );
}

export function activeGoals(goals: Goal[]): Goal[] {
  return goals.filter((goal) => goalProgress(goal) < 100);
}
