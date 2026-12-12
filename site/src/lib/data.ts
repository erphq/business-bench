// Public site metadata and task definitions. Loading this module must not open a campaign ledger.
import fs from "node:fs";
import path from "node:path";
import tasksJson from "../data/tasks.json";

function findRoot(): string {
  let d = process.cwd();
  for (let i = 0; i < 6; i++) {
    if (fs.existsSync(path.join(d, "tasks", "desk")) && fs.existsSync(path.join(d, "site", "src", "data", "tasks.json"))) return d;
    d = path.dirname(d);
  }
  throw new Error("business-bench repo root not found above " + process.cwd());
}
export const ROOT = findRoot();
export const REPO = "https://github.com/erphq/business-bench";
export const SITE = "https://businessbench.org";
export const X_USERNAME = "businessevals";
export const X_PROFILE = `https://x.com/${X_USERNAME}`;
export const SITE_VERSION = "1.0.0";
export const ORG = { name: "ERP.AI", url: "https://erp.ai" };
export const AUTHORS = ["Somesh Misra", "Somnath Misra", "Shashank Dixit"];

export const CATEGORIES: { id: string; label: string; deliverable: string }[] = [
  { id: "spreadsheet", label: "Spreadsheet", deliverable: "Reconciled, calculated, or reshaped workbook" },
  { id: "bookkeeping", label: "Bookkeeping", deliverable: "Reconciliation, schedule, transaction classifications" },
  { id: "reports", label: "Reports", deliverable: "Data summary and source-grounded memo" },
  { id: "reformatting", label: "Reformatting", deliverable: "Destination-compatible import file" },
  { id: "extraction", label: "Extraction", deliverable: "Structured records extracted from documents" },
  { id: "drafting", label: "Drafting", deliverable: "Business text preserving required facts and rules" },
  { id: "tooling", label: "Tooling", deliverable: "Small file-based tool or static page" },
];
export const CATEGORY_LABEL = Object.fromEntries(CATEGORIES.map((c) => [c.id, c.label]));

export interface Check { type: string; name: string; required: boolean }
export interface DeskTask {
  id: string; category: string; title: string; ask: string; timeout_s: number;
  checks: Check[]; workspaceFiles: string[]; customCheck: boolean; deliverables: string[];
}
export interface BuildTask {
  id: string; category: string; title: string; ask: string; seed: string[]; timeout_per_turn_s: number;
  changes: { n: number; ask: string; items: number }[]; checklistItems: number; tags: Record<string, number>; coreItems: number[];
}
export function deskTasks(): DeskTask[] { return (tasksJson as any).desk as DeskTask[]; }
export function buildTasks(): BuildTask[] { return (tasksJson as any).build as BuildTask[]; }

/** Process-track pilot tasks: an agent works inside bb-erp over several business days; graded on system state. */
export interface ProcessTask {
  id: string; title: string; family: string; band: string; summary: string;
  agent: { name: string; title: string }; company: string; start: string; grading_date: string;
  turns: { n: number; date: string; budget_s: number; from: string; request: string }[];
  checks: { type: string; name: string; cites: string[] }[];
  negative_controls: { name: string; fails: string[] }[];
  handbook: { file: string; clauses: string[]; markdown: string }[];
}
export function processTasks(): ProcessTask[] { return (tasksJson as any).process as ProcessTask[]; }

export const FAMILY_LABEL: Record<string, string> = {
  "requisitions-and-purchasing": "Requisitions and purchasing", "receiving-matching-paying": "Receiving, matching and paying",
  "finance-questions": "Finance questions", "record-to-report": "Record to report", "plan-to-produce": "Plan to produce",
};

const read = (rel: string) => fs.readFileSync(path.join(ROOT, rel), "utf8");
export function readRepoFile(rel: string): string { return read(rel); }

export const fmt = {
  pct: (x: number, d = 1) => `${(x * 100).toFixed(d)}%`,
  usd: (x: number, d = 2) => `$${x.toFixed(d)}`,
  int: (n: number) => n.toLocaleString("en-US"),
  m: (n: number) => (n / 1e6).toFixed(1) + "M",
};
