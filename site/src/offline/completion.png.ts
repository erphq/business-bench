import sharp from "sharp";
import { pilotRows, pilotTasks, pilotDate } from "@/lib/direct-pilot";

const ink = "#142338", muted = "#536477", accent = "#6341c9";
const text = (x: number, y: number, s: string, size: number, fill = ink, bold = false, end = false, serif = false) =>
  `<text x="${x}" y="${y}" fill="${fill}" font-family="${serif ? "Georgia" : "Arial"}" font-size="${size}" font-weight="${bold ? 700 : 400}" text-anchor="${end ? "end" : "start"}">${s.replaceAll("&","&amp;").replaceAll("<","&lt;")}</text>`;

export async function GET() {
  const total = pilotTasks.length;
  const parts = [
    '<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="630" viewBox="0 0 1200 630"><rect width="1200" height="630" fill="white"/>',
    '<rect x="46" y="35" width="40" height="40" rx="8" fill="#142338"/><path d="M56 66v-10h5v10zm15 0V44h5v22z" fill="white"/><path d="M63.5 66V50h5v16z" fill="#74abff"/>',
    text(100, 67, "Business Bench", 34, ink, false, false, true),
    text(1154, 63, "businessbench.org  ·  " + pilotDate, 23, muted, false, true),
    text(46, 148, "Which models completed the business tasks?", 52, ink, false, false, true),
    text(46, 196, `Small ${total}-task pilot  ·  One response per task and model  ·  No tools`, 26, muted),
    text(46, 265, "Rank", 21, muted),
    text(137, 265, "Model", 21, muted),
    text(405, 265, "Completion rate", 21, muted),
    text(960, 265, "Passed", 21, muted, false, true),
    text(1154, 265, "Median time", 21, muted, false, true),
    '<path d="M46 282H1154M46 510H1154" stroke="#ced5df"/>',
  ];
  pilotRows.forEach((row, i) => {
    const y = 282 + (i + 0.5) * (228 / pilotRows.length);
    const color = row.rank === 1 ? accent : ink;
    parts.push(
      text(46, y + 10, "#" + row.rank, 25, color, true),
      text(137, y + 10, row.name, 27, color, true),
      text(826, y + 10, (100 * row.rate).toFixed(1) + "%", 27, color, true, true),
      text(960, y + 10, `${row.passed}/${total}`, 27, ink, false, true),
      text(1154, y + 10, row.median.toFixed(1) + " s", 27, ink, false, true),
    );
    // Each filled segment represents one completed task. Equal ranks share a color.
    const step = 300 / total;
    for (let j = 0; j < total; j++) {
      const fill = j >= row.passed ? "#e8edf5" : row.rank === 1 ? accent : "#899bb7";
      parts.push(`<rect x="${405 + j*step}" y="${y-16}" width="${step-3}" height="32" rx="4" fill="${fill}"/>`);
    }
  });
  parts.push(
    text(46, 554, "A task counted as complete only if the response passed every mandatory check.", 23, ink),
    text(46, 596, "Business Bench  ·  Codex CLI subscription  ·  Per-attempt prices unavailable", 22, muted),
    "</svg>",
  );
  const png = await sharp(Buffer.from(parts.join("")), { density:144 }).resize(1200, 630).png().toBuffer();
  return new Response(new Uint8Array(png), { headers: { "Content-Type":"image/png" } });
}
