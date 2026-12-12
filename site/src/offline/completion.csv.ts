import { directCsv } from "@/lib/direct-pilot";

export function GET() {
  return new Response(directCsv, {headers:{"Content-Type":"text/csv; charset=utf-8"}});
}
