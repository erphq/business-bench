import catalogue from "@/data/case-catalogue.json";

export type CaseRow = [id: string, template: number, files: number, checks: number];

// Compact template references for the public index. Case IDs and workflow IDs stay stable.
export const templates = catalogue.templates.filter(t => t.split === "evaluation");
const position = new Map(templates.map((t, i) => [t.id, i]));
export const cases: CaseRow[] = [];
for (const [id, idx, files, checks] of catalogue.cases as CaseRow[]) {
  const source = catalogue.templates[idx];
  if (source.split !== "evaluation") continue;
  const template = position.get(source.id);
  if (template === undefined) throw Error("Missing workflow for " + id);
  cases.push([id, template, files, checks]);
}

// The seven practice ZIPs use different workflows and never count toward the benchmark.
export const samples = catalogue.samples.map(({ template, ...sample }) => {
  const t = catalogue.templates[template];
  if (t.split !== "development" || position.has(t.id)) throw Error("Invalid sample " + sample.id);
  return { ...sample, domain: t.domain, title: t.title };
});
export const domains = [...new Set(templates.map(t => t.domain))].sort();
export const coverage = domains.map(domain => {
  const group = templates.filter(t => t.domain === domain);
  const count = group.reduce((n, t) => n + t.count, 0);
  return { domain, templates: group.length, count };
});
