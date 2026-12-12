import {frontierCsv} from "@/lib/frontier";
export const GET = () => new Response(frontierCsv,{headers:{"Content-Type":"text/csv; charset=utf-8"}});
