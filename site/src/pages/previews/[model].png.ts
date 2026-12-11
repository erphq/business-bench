import sharp from "sharp";
import { comparison } from "@/lib/model-comparison";
import { modelGraphic } from "@/lib/model-graphic";
export { getStaticPaths } from "../charts/[model].png";

// Use the entire upper panel as the link card so networks don't clip the labels.
export async function GET({ props }: { props: { model: string, group: string } }) {
  const { rows, tasks, label } = comparison(props.group);
  const svg = modelGraphic(rows, tasks, props.model, label);
  const png = await sharp(Buffer.from(svg), { density: 144 })
    .extract({ left: 0, top: 0, width: Math.max(2120, 228 + 372 * rows.length), height: 1113 })
    .resize(1200, 630, { fit: "contain", background: "white" }).png().toBuffer();
  return new Response(new Uint8Array(png), { headers: { "Content-Type": "image/png" } });
}
