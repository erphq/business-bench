import type { Row } from "./model-comparison";

// Scale only a measured, complete row. Don't round until the currency is displayed.
export function estimate(mean: number | null, attempts: number) {
  if (mean === null || !Number.isFinite(mean) || mean < 0) return null;
  if (!Number.isInteger(attempts) || attempts < 1 || attempts > 1_000_000) return null;
  return mean * attempts;
}

// Use observed attempts, including unsuccessful ones, regardless of the requested volume.
export function costPerPass({ cost, attempts, passed }: Pick<Row, "cost" | "attempts" | "passed">) {
  if (cost === null || !Number.isFinite(cost) || cost < 0) return null;
  if (!Number.isSafeInteger(attempts) || !Number.isSafeInteger(passed) || passed <= 0 || passed > attempts) return null;
  return cost * attempts / passed;
}

export function dollars(value: number, decimals = 2) {
  return value.toLocaleString("en-US", {style:"currency", currency:"USD", minimumFractionDigits:decimals, maximumFractionDigits:decimals});
}
