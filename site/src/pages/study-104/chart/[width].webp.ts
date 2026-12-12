import sharp from "sharp";
import { studyChartWidths } from "@/lib/study-chart";

// Reuse the same sizes for the research article and the no-script chart.
export const getStaticPaths = () => studyChartWidths.map(width => ({ params: { width: String(width) } }));

export async function GET({ params }: { params: { width: string } }) {
  const image = await sharp("public/study-104.png").resize(Number(params.width)).webp({ quality: 90 }).toBuffer();
  return new Response(new Uint8Array(image), { headers: { "Content-Type": "image/webp" } });
}
