// This module runs both in the browser and while generating the static downloads.
// Keep the ledger and server dependencies out of the client bundle.
import type { StudyRow } from "./study104";

export const studyOrders = ["-passed", "passed", "median", "-median", "cost", "-cost"] as const;
export type StudyOrder = typeof studyOrders[number];
export type StudyMetric = "passed" | "median" | "cost";
export const studyOrderLabel: Record<StudyOrder,string> = {
  "-passed": "Highest completion first",
  passed: "Lowest completion first",
  median: "Fastest median time first",
  "-median": "Slowest median time first",
  cost: "Lowest cost per pass first",
  "-cost": "Highest cost per pass first",
};

export function studyOrder(key: StudyMetric, ascending: boolean): StudyOrder {
  return ascending ? key : `-${key}`;
}

type Sortable = { passed:number; median:number } & ({ cost:number|null } | { costPerPass:number|null });

export function sortStudyRows<T extends Sortable>(rows: readonly T[], order: StudyOrder): T[] {
  const ascending = !order.startsWith("-");
  const key = ascending ? order : order.slice(1);
  const value = (r:T) => key === "passed" ? r.passed : key === "median" ? r.median :
    ("cost" in r ? r.cost : r.costPerPass);
  // A stable sort retains the original completion order on ties. A zero-pass cost
  // is undefined and stays last in both directions. Never recalculate ranks here.
  return [...rows].sort((a,b) => {
    const x = value(a), y = value(b);
    if (x === null || y === null) return Number(x === null) - Number(y === null);
    return (x - y) * (ascending ? 1 : -1);
  });
}

export function studyDownload(asset:string, order:StudyOrder, ext:"csv"|"png") {
  if (ext === "csv" && order === "-passed") {
    return asset === "all" ? "/study-104.csv" : "/study-104/views/" + asset + ".csv";
  }
  return "/study-104/order/" + order + "/" + asset + "." + ext;
}

type View = { key:string; scope:string; n:number; rows:StudyRow[] };
export type OrderedStudyProps = { order:StudyOrder; view:View };

export function studyOrderPaths(rows:StudyRow[], views:View[], ext:"csv"|"png") {
  const all = { key:"all", scope:"All tasks", n:rows[0].attempts.length, rows };
  return studyOrders.flatMap(order => {
    if (ext === "csv" && order === "-passed") return [];
    return [all, ...views].map(view => ({
      params: {order, view:view.key},
      props: {order, view:{...view, rows:sortStudyRows(view.rows,order)}},
    }));
  });
}
