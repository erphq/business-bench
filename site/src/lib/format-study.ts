// Public measurements should not depend on a pilot study or its rate card.
export function money(value: number | null) {
  if (value === null) return "—";
  if (value === 0) return "$0";
  if (value < 0.00001) return "<$0.00001";
  return "$" + value.toFixed(value < 0.01 ? 5 : value < 1 ? 4 : 2);
}

export const percent = (rate: number) => (rate * 100).toFixed(1) + "%";
