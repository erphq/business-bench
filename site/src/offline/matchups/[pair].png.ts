import sharp from "sharp";
import { matchups, matchupData, type Matchup } from "@/lib/matchups";
import { dateLabel, modelColor, percent } from "@/lib/model-comparison";

export function getStaticPaths() {
  return matchups.map(pair => ({ params: { pair: pair.slug }, props: pair }));
}

const ink = "#142338", muted = "#536477";
const text = (x: number, y: number, s: string, size = 21, fill = ink, bold = false, end = false, serif = false) =>
  `<text x="${x}" y="${y}" fill="${fill}" font-family="${serif ? "Georgia" : "Arial"}" font-size="${size}" font-weight="${bold ? 700 : 400}" text-anchor="${end ? "end" : "start"}">${s.replaceAll("&","&amp;").replaceAll("<","&lt;")}</text>`;

export async function GET({ props }: { props: Matchup }) {
  const { overall } = matchupData(props);
  const rows = overall.sides.flat();
  const parts = [
    '<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="630" viewBox="0 0 1200 630"><rect width="1200" height="630" fill="white"/>',
    '<rect x="46" y="35" width="40" height="40" rx="8" fill="#142338"/><path d="M56 66v-10h5v10zm15 0V44h5v22z" fill="white"/><path d="M63.5 66V50h5v16z" fill="#74abff"/>',
    text(100, 67, "Business Bench", 34, ink, false, false, true),
    text(1154, 63, "businessbench.org", 23, muted, false, true),
    text(46, 145, props.left + " vs " + props.right, 52, ink, false, false, true),
    text(46, 189, overall.tasks + " business file tasks  ·  " + rows[0].attempts + " attempts per setup", 24, muted),
    text(46, 251, "Model and agent", 20, muted),
    text(400, 251, "Pass rate", 20, muted),
    text(955, 251, "Median time", 20, muted, false, true),
    text(1154, 251, "Mean cost", 20, muted, false, true),
  ];
  rows.forEach((r, i) => {
    const y = 266 + (i + 0.5) * (286 / rows.length);
    parts.push(
      text(46, y - 4, r.model, 23, ink, true),
      text(46, y + 21, r.agent + " · " + dateLabel(r.date), 19, muted),
      `<rect x="400" y="${y-14}" width="312" height="28" rx="4" fill="#edf0f4"/><rect x="400" y="${y-14}" width="${312*r.rate}" height="28" rx="4" fill="${modelColor(r.model)}"/>`,
      text(805, y + 8, percent(r.rate), 24, ink, true, true),
      text(955, y + 8, r.seconds === null ? "—" : r.seconds.toFixed(1) + " s", 23, ink, false, true),
      text(1154, y + 8, r.cost === null ? "—" : "$" + r.cost.toFixed(4), 23, ink, false, true),
    );
  });
  parts.push('<path d="M46 266H1154M46 560H1154" stroke="#ced5df"/>',
    text(46, 601, "Time and estimated cost are per attempt. A dash means no estimate was published.", 21, muted), "</svg>");
  const png = await sharp(Buffer.from(parts.join("")), { density: 144 }).resize(1200, 630).png().toBuffer();
  return new Response(new Uint8Array(png), { headers: { "Content-Type": "image/png" } });
}
