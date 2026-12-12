import { studyCsv } from "@/lib/study104";
export const GET = () => new Response(studyCsv,{headers:{"Content-Type":"text/csv; charset=utf-8"}});
