import sharp from "sharp";
import { studyDate, studyRows, taskCount, type StudyRow } from "@/lib/study104";

type Pair = { a: StudyRow; b: StudyRow };

export const getStaticPaths = () => studyRows.flatMap(a =>
  studyRows.filter(b => a.id < b.id).map(b => ({
    params: { pair: a.id + "-vs-" + b.id },
    props: { a, b },
  })),
);

const ink = "#142338", muted = "#536477", violet = "#6341c9", teal = "#007e75";
const rect = (x: number, y: number, width: number, height: number, fill: string, radius = 0) =>
  `<rect x="${x}" y="${y}" width="${width}" height="${height}" fill="${fill}" rx="${radius}"/>`;
const text = (x: number, y: number, value: string, size: number, fill = ink, weight = 400, end = false, serif = false) =>
  `<text x="${x}" y="${y}" font-family="${serif ? "Georgia, serif" : "Arial, sans-serif"}" font-size="${size}" fill="${fill}" font-weight="${weight}" text-anchor="${end ? "end" : "start"}">${value.replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;")}</text>`;

function cost(value: number | null) {
  if (value === null) return "—";
  if (value < 0.00001) return "<$0.00001";
  return "$" + value.toFixed(value < 0.01 ? 5 : value < 1 ? 4 : 2);
}

function matchup({ a, b }: Pair) {
  // Pair by the task ID, even when the two sets of attempts arrive in different orders.
  const outcomes = new Map(b.attempts.map(t => [t.task, t.passed]));
  let both = 0;
  for (const t of a.attempts) {
    if (t.passed && outcomes.get(t.task)) both++;
    if (!outcomes.delete(t.task)) throw Error("Unmatched study task " + t.task);
  }
  if (outcomes.size || a.attempts.length !== taskCount || b.attempts.length !== taskCount)
    throw Error("Incomplete paired study");
  return [
    { label: a.name + " only", count: a.passed - both, color: violet },
    { label: "Both passed", count: both, color: "#aabbd3" },
    { label: b.name + " only", count: b.passed - both, color: teal },
    { label: "Neither passed", count: taskCount - a.passed - b.passed + both, color: "#dce3ee" },
  ];
}

export async function GET({ props }: { props: Pair }) {
  const { a, b } = props;
  const title = a.name + " vs " + b.name;
  const svg = [
    '<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="700" viewBox="0 0 1200 700">',
    rect(0, 0, 1200, 700, "white"),
    rect(42, 29, 40, 40, ink, 8),
    rect(52, 50, 5, 10, "white"), rect(60, 44, 5, 16, "#74abff"), rect(68, 38, 5, 22, "white"),
    text(96, 61, "Business Bench", 34, ink, 400, false, true),
    text(1158, 57, "businessbench.org/completion/104  ·  " + studyDate, 22, muted, 400, true),
    text(42, 134, title, title.length > 40 ? 43 : 49, ink, 400, false, true),
    text(42, 175, taskCount + " matched tasks  ·  One reply, no tools  ·  32,768-token limit  ·  OpenRouter", 24, muted),
    text(42, 230, "Model", 20, muted),
    text(391, 230, "Completion rate", 20, muted),
    text(780, 230, "Passed", 20, muted, 400, true),
    text(959, 230, "Median time", 20, muted, 400, true),
    text(1158, 230, "Cost per pass", 20, muted, 400, true),
    rect(42, 246, 1116, 1, "#ced5df"),
  ];
  [a, b].forEach((row, i) => {
    const y = 280 + 65 * i;
    const color = i === 0 ? violet : teal;
    svg.push(
      text(42, y + 8, row.name, row.name.length > 20 ? 22 : 25, color, 700),
      rect(391, y - 10, 176, 20, "#e5eaf2", 4),
      rect(391, y - 10, 176 * row.rate, 20, color, 4),
      text(675, y + 8, (100 * row.rate).toFixed(1) + "%", 24, color, 700, true),
      text(780, y + 8, row.passed + "/" + taskCount, 23, ink, 400, true),
      text(959, y + 8, row.median.toFixed(1) + " s", 24, ink, 400, true),
      text(1158, y + 8, cost(row.costPerPass), 24, ink, 700, true),
      rect(42, y + 32, 1116, 1, i === 0 ? "#e7ebf1" : "#ced5df"),
    );
  });
  svg.push(
    text(42, 430, "How often did both models pass?", 30, ink, 400, false, true),
    text(1158, 428, "One square per task, grouped by outcome", 20, muted, 400, true),
  );
  let square = 0;
  matchup(props).forEach(({ label, count, color }, i) => {
    for (let j = 0; j < count; j++, square++)
      svg.push(rect(42 + (square % 26) * 28, 465 + Math.floor(square / 26) * 28, 24, 24, color, 4));
    const y = 471 + 32 * i;
    svg.push(
      rect(805, y - 9, 18, 18, color, 3),
      text(836, y + 7, label, label.length > 26 ? 18 : 20),
      text(1158, y + 7, String(count), 22, ink, 700, true),
    );
  });
  svg.push(
    rect(42, 604, 1116, 1, "#ced5df"),
    text(42, 640, "A pass requires every mandatory check. Median time includes unsuccessful attempts.", 21, ink),
    text(42, 673, "Cost per pass is total API spend in USD, including failures, divided by tasks passed.", 21, muted),
    "</svg>",
  );
  const png = await sharp(Buffer.from(svg.join("")), { density: 144 }).png().toBuffer();
  return new Response(new Uint8Array(png), { headers: { "Content-Type": "image/png" } });
}
