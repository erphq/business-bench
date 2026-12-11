import sharp from "sharp";
import { chartOptions, comparison, groups } from "@/lib/model-comparison";
import { modelGraphic } from "@/lib/model-graphic";

export function getStaticPaths() {
  return groups.flatMap(({ id }) => chartOptions(comparison(id).rows, id).map(({ slug, model }) =>
    ({ params: { model: slug }, props: { model, group: id } })));
}

export async function GET({ props }: { props: { model: string, group: string } }) {
  const { rows, tasks, label } = comparison(props.group);
  const svg = modelGraphic(rows, tasks, props.model, label);
  const png = await sharp(Buffer.from(svg), { density: 144 }).png().toBuffer();
  return new Response(new Uint8Array(png), { headers: { "Content-Type": "image/png" } });
}
