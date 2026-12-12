import { pairedCsv } from "@/lib/neon-astra";
export function GET() {
  return new Response(pairedCsv(),{headers:{"Content-Type":"text/csv; charset=utf-8"}});
}
