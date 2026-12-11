import { priceCsv } from "@/lib/pricing";

export function GET() {
  return new Response(priceCsv(), {headers:{"Content-Type":"text/csv; charset=utf-8"}});
}
