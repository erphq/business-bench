import sharp from "sharp";

type ChartRow = {
  model: string;
  name: string;
  passed: number;
  rank: number;
  median: number;
  totalUsd: number;
};

type ChartOptions = {
  preview?: boolean;
  highlight?: string;
  limit?: number;
  tasks?: number;
  scope?: string;
  study104?: boolean;
  preserveOrder?: boolean;
  caption?: string;
};

const ink = "#142338", muted = "#536477", accent = "#6341c9";
const text = (x: number, y: number, value: string, size: number, fill = ink, weight = 400, align = "start", serif = false) =>
  `<text x="${x}" y="${y}" fill="${fill}" font-family="${serif ? "Georgia, serif" : "Arial, sans-serif"}" font-size="${size}" font-weight="${weight}" text-anchor="${align}">${value.replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;")}</text>`;
const rect = (x: number, y: number, w: number, h: number, color: string, radius = 0) =>
  `<rect x="${x}" y="${y}" width="${w}" height="${h}" fill="${color}" rx="${radius}"/>`;

function costLabel(row: ChartRow) {
  if (!row.passed) return "—";
  const cost = row.totalUsd / row.passed;
  if (!cost) return "$0.00";
  if (cost < 0.00001) return "<$0.00001";
  return "$" + cost.toFixed(cost < 0.01 ? 5 : cost < 1 ? 4 : 2);
}

export async function routeChart(
  rows: ChartRow[],
  date: string,
  { preview = false, highlight, limit=8192, tasks=8, scope, study104=false, preserveOrder=false, caption }: ChartOptions = {},
): Promise<Response> {
  if (!rows.length) throw new Error("A completion chart needs at least one measured model");
  const ranked = preserveOrder ? rows : [...rows].sort((a, b) => a.rank - b.rank);
  for (const row of ranked) {
    if (!Number.isInteger(row.passed) || row.passed < 0 || row.passed > tasks ||
        !Number.isFinite(row.totalUsd) || row.totalUsd < 0 || !Number.isFinite(row.median) || row.median < 0)
      throw new Error("Invalid completion chart measurement for " + row.model);
  }
  const focus = ranked.find(r => r.model === highlight);
  if (highlight && !focus) throw new Error("Unknown completion chart highlight");
  const maxRows = limit===32768 ? 7 : 5;
  const cropped = preview && ranked.length > maxRows;
  const visible = cropped ? ranked.slice(0, maxRows) : ranked;
  // A model-specific social card keeps the selected row and its actual rank.
  if (cropped && focus && !visible.includes(focus)) visible[maxRows-1] = focus;

  const top = 240;
  const step = preview ? 280 / visible.length : 60;
  const bottom = top + visible.length * step;
  const height = bottom + 110;
  const parts = [
    `<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="${height}" viewBox="0 0 1200 ${height}">`,
    rect(0, 0, 1200, height, "white"),
    rect(42, 29, 40, 40, ink, 8),
    rect(52, 50, 5, 10, "white"), rect(60, 44, 5, 16, "#74abff"), rect(68, 38, 5, 22, "white"),
    text(96, 61, "Business Bench", 34, ink, 400, "start", true),
    text(1158, 57, "businessbench.org/completion" + (tasks===104 || study104 ? "/104" : limit===8192 ? "/8192" : "") + "  ·  " + date, 22, muted, 400, "end"),
    text(42, 134, scope ? scope+" · Task completion" : tasks === 104 ? "Model rankings on business tasks" : "AI task completion rankings", scope ? 41 : 53, ink, 400, "start", true),
    text(1158, 131, cropped ? `Showing ${visible.length} of ${rows.length} models` : `${rows.length} ${rows.length === 1 ? "model" : "models"}`, 22, muted, 400, "end"),
    text(42, 175, `OpenRouter  ·  ${tasks} ${tasks===1?"task":"tasks"}  ·  One reply, no tools  ·  ${limit.toLocaleString("en-US")} token limit per task`, 25, muted),
    text(42, 222, "Rank", 20, muted),
    text(116, 222, "Model", 20, muted),
    text(436, 222, "Completion rate", 20, muted),
    text(791, 222, "Passed", 20, muted, 400, "end"),
    text(959, 222, "Median time", 20, muted, 400, "end"),
    text(1158, 222, "Cost per pass", 20, muted, 400, "end"),
    rect(42, top, 1116, 1, "#ced5df"),
  ];
  visible.forEach((row, i) => {
    const y = top + (i + 0.5) * step;
    const selected = focus === row;
    const emphasize = focus ? selected : row.rank === 1;
    const color = emphasize ? accent : ink;
    if (selected || i % 2 === 1) parts.push(rect(27, y-step/2+1, 1146, step-2, selected ? "#f2efff" : "#f7f9fc", 7));
    if (selected) parts.push(rect(27, y-17, 5, 34, accent, 2));
    const nameSize = row.name.length > 20 ? 21 : 24;
    parts.push(
      text(42, y+8, "#" + row.rank, 22, emphasize ? accent : muted, 700),
      text(116, y+8, row.name, nameSize, color, 700),
      text(690, y+8, (100 * row.passed / tasks).toFixed(1) + "%", 23, color, 700, "end"),
      text(791, y+8, `${row.passed}/${tasks}`, 23, ink, 400, "end"),
      text(959, y+8, row.median.toFixed(1) + " s", 23, ink, 400, "end"),
      text(1158, y+8, costLabel(row), 23, color, 700, "end"),
    );
    if(tasks>20) {
      parts.push(rect(436,y-10,146,20,"#e2e8f1",4));
      if(row.passed)parts.push(rect(436,y-10,146*row.passed/tasks,20,emphasize?accent:"#8299ba",4));
    } else for (let j = 0; j < tasks; j++) {
      const fill = j >= row.passed ? "#e2e8f1" : emphasize ? accent : "#8299ba";
      parts.push(rect(436 + 160*j/tasks, y-13, 160/tasks-3, 26, fill, 3));
    }
  });
  const defaultCaption = scope?.includes("Open weights")
    ? "Ranks include all models in this task group. Only open-weight models are shown."
    : tasks > 20
      ? "A task passes when it meets every required check. Ties share a rank. Median time includes failures."
      : "One segment per completed task. Cutoffs count as failures. Ties share a rank.";
  parts.push(
    rect(42, bottom, 1116, 1, "#ced5df"),
    text(42, bottom+40, caption ?? defaultCaption, 22),
    text(42, bottom+77, "Cost per pass is total API spend in USD divided by tasks passed. A dash means zero passes.", 21, muted),
    "</svg>",
  );
  const image = sharp(Buffer.from(parts.join("")), { density: 144 });
  if (preview) image.resize(1200, 630);
  const png = await image.png().toBuffer();
  return new Response(new Uint8Array(png), { headers: { "Content-Type": "image/png" } });
}
