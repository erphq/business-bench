import { studyData } from "@/lib/study104";
export const GET = () => new Response(studyData,{headers:{"Content-Type":"application/json; charset=utf-8"}});
