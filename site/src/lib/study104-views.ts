import { CATEGORIES } from "./data";
import { processGroups } from "./process-rankings";
import { studyRows, type StudyAttempt, type StudyRow } from "./study104";

type Group = { id: string; label: string; kind: "all" | "process" | "category"; n: number };
type StudyView = Group & { rows: StudyRow[] };

export function studyGroups(tasks: StudyAttempt[]): Group[] {
  const processes = processGroups.map(({ id, label }) => ({
    id, label, kind: "process" as const, n: tasks.filter(t => t.process === label).length,
  })).filter(g => g.n > 1).sort((a, b) => b.n - a.n);
  const categories = CATEGORIES.map(({ id, label }) => ({
    id, label, kind: "category" as const, n: tasks.filter(t => t.category === id).length,
  })).filter(g => g.n > 0);
  // Untagged tasks and the single finance case still count in the full study and file categories.
  const groups: Group[] = [{ id: "all", label: "All tasks", kind: "all", n: tasks.length }, ...processes, ...categories];
  if (new Set(groups.map(g => g.id)).size !== groups.length) throw Error("Duplicate 104-task group key");
  return groups;
}

export function rankStudyGroup(rows: StudyRow[], group: Group): StudyRow[] {
  const scores = rows.map(row => {
    const attempts = row.attempts.filter(t => group.kind === "all" ||
      (group.kind === "process" ? t.process === group.label : t.category === group.id));
    if (!attempts.length || attempts.length !== group.n) throw Error("Mismatched study group " + group.id);
    const passed = attempts.filter(t => t.passed).length;
    const times = attempts.map(t => t.seconds).sort((a, b) => a - b);
    const median = (times[Math.floor((group.n - 1) / 2)] + times[Math.floor(group.n / 2)]) / 2;
    const totalUsd = attempts.reduce((sum, t) => sum + t.reported_usd, 0);
    return { ...row, attempts, median, totalUsd, passed, rate: passed / group.n,
      costPerPass: passed ? totalUsd / passed : null };
  }).sort((a, b) => b.passed - a.passed || a.median - b.median);
  return scores.map(row => ({ ...row, rank: 1 + scores.filter(r => r.passed > row.passed).length }));
}

export function study104Views(rows: StudyRow[]): StudyView[] {
  return studyGroups(rows[0]?.attempts ?? []).map(group => ({ ...group, rows: rankStudyGroup(rows, group) }));
}

// Apply the weights filter after ranking, so the chart, table and CSV retain identical ranks.
export const study104Downloads = study104Views(studyRows).flatMap(({ id, label, n, rows }) => {
  const open = rows.filter(row => row.open);
  return [
    ...(id === "all" ? [] : [{ key: id, scope: label, n, rows }]),
    ...(open.length ? [{ key: id + "-open", scope: label + " · Open weights", n, rows: open }] : []),
  ];
});

/** Compact per-view totals for the linked chart, rankings, task comparison and evidence. */
export function studyScopes(rows: StudyRow[]): import("./study-scope").Scope[] {
  return study104Views(rows).map(({ rows, ...group }) => ({
    ...group, open: false, taskIds: rows[0].attempts.map(t => t.task),
    scores: rows.map(({id, name, open, rank, passed, rate, median, costPerPass, totalUsd, attempts}) => ({
      id, name, open, rank, passed, rate, median, cost: costPerPass, spend: totalUsd,
      met: attempts.reduce((n, t) => n + (t.met ?? 0), 0),
      required: attempts.reduce((n, t) => n + t.required, 0),
      ungraded: attempts.reduce((n, t) => n + (t.met === null ? t.required : 0), 0),
    })),
  }));
}
