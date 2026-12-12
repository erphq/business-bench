import { allStudies, processCsv } from "@/lib/frontier";
export const getStaticPaths = () => allStudies.map(s=>({params:{key:s.key},props:{study:s}}));
export const GET = ({props:{study}}:{props:{study:typeof allStudies[number]}}) =>
  new Response(processCsv(study.rows,study.limit),{headers:{"Content-Type":"text/csv; charset=utf-8"}});
