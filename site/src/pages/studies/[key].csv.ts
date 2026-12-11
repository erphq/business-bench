import { filteredStudies, processCsv } from "@/lib/frontier";
export const getStaticPaths = () => filteredStudies.map(s=>({params:{key:s.key},props:{study:s}}));
export const GET = ({props:{study}}:{props:{study:typeof filteredStudies[number]}}) =>
  new Response(processCsv(study.rows),{headers:{"Content-Type":"text/csv; charset=utf-8"}});
