// Small, shared view model. Never ship the full attempt ledger just to change a filter.
export type Score = {
  id: string; name: string; open: boolean; rank: number; passed: number; rate: number;
  median: number; cost: number | null; spend: number;
  met: number; required: number; ungraded: number;
};
export type Scope = {
  id: string; label: string; kind: "all" | "process" | "category"; n: number;
  taskIds: string[]; open: boolean; scores: Score[];
};

let current: Scope | undefined;
const subscribers = new Set<(scope: Scope) => void>();

// Astro loads the components as separate modules. Late subscribers get the same initial view.
export function onScope(render: (scope: Scope) => void) {
  subscribers.add(render);
  if (current) render(current);
}

export function setScope(view: Scope, open: boolean) {
  current = open ? { ...view, open, scores: view.scores.filter(row => row.open) } : view;
  for (const render of subscribers) render(current);
  return current;
}

// Each control updates its own query keys. Share links discard unrelated tracking parameters.
export function studyUrl(hash: string) {
  const params = new URL(location.href).searchParams;
  const area = location.pathname.startsWith("/compare/");
  const local = (area || location.pathname === "/leaderboard") &&
    ["#chart", "#study-104", "#head-to-head"].includes(hash);
  const url = new URL(local ? location.pathname : "/completion/104", location.origin);
  for (const key of ["process", "category", "weights", "order", "axis", "focus", "minCompletion", "maxCost", "maxTime", "pair"]) {
    if (area && ["process", "category", "weights"].includes(key)) continue;
    const value = params.get(key);
    if (value) url.searchParams.set(key, value);
  }
  if (area && !local && current && current.kind !== "all") url.searchParams.set(current.kind, current.id);
  url.hash = hash;
  return url;
}
