import {extendedCsv} from "@/lib/frontier";
export const GET = () => new Response(extendedCsv,{headers:{"Content-Type":"text/csv; charset=utf-8"}});
