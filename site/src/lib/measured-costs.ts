import type { StudyRow } from "./study104";
import { dollars, estimate } from "./volume";

export function costLedger(rows: StudyRow[]) {
  return rows.map(({ id, name, passed, rate, median, totalUsd, attempts, costPerPass }) => ({
    id, name, passed, rate, median, totalUsd, costPerPass,
    failedUsd: attempts.reduce((sum, a) => sum + (a.passed ? 0 : a.reported_usd), 0),
  })).sort((a, b) => (a.costPerPass ?? Infinity) - (b.costPerPass ?? Infinity));
}

export function unitCost(value: number | null) {
  return value === null ? "—" : dollars(value, value < 0.01 ? 5 : 4);
}

export function projectCost(value: number | null, passes: number) {
  const projected = estimate(value, passes);
  return projected === null ? "—" : dollars(projected, projected < 0.1 ? 5 : 2);
}

export function costLink(path: string, group: string, passes: number, model = "") {
  const params = new URLSearchParams({ passes: String(passes) });
  if (group !== "all") params.set("group", group);
  if (model) params.set("model", model);
  return path + "?" + params + "#measured";
}
