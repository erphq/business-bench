import { study104Views } from "@/lib/study104-views";
import { studyRows } from "@/lib/study104";
import { processGroups } from "@/lib/process-rankings";
import { CATEGORIES } from "@/lib/data";
import areaPages from "@/data/areas.json";

export const areas = [
  ...processGroups.map(g => ({...g, kind:"process"})),
  ...CATEGORIES.map(g => ({...g, kind:"category"})),
];
export const names: Record<string,string> = Object.fromEntries(
  Object.entries(areaPages).map(([id, page]) => [id, page.name])
);
const views = study104Views(studyRows);
export const rankedAreas = areas.flatMap(({id}) => {
  const view = views.find(g => g.id === id);
  return view && view.n > 1 ? [view] : [];
});
export function areaResults(id: string) {
  const area = areas.find(g => g.id === id)!;
  const rows = views.find(g => g.id === id)?.rows ?? [];
  const n = studyRows[0].attempts.filter(a => area.kind === "process" ? a.process === area.label : a.category === id).length;
  // Tied leaders share the rank. The overview features the least expensive of them.
  const leader = rows.filter(r => r.rank === 1).sort((a,b) => a.costPerPass! - b.costPerPass!)[0];
  const eligible = rows.filter(row => row.rate >= 0.8);
  const best = [...eligible].sort((a,b) => a.costPerPass! - b.costPerPass!)[0];
  const fastest = [...eligible].sort((a,b) => a.median - b.median)[0];
  return {n,rows,leader,best,fastest};
}
