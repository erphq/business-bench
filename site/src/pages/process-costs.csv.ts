import { processCsv } from "@/lib/process-costs";

export function GET() {
  return new Response(processCsv(), {headers:{"Content-Type":"text/csv; charset=utf-8"}});
}
