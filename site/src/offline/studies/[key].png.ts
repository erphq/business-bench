import { allStudies, frontierDate } from "@/lib/frontier";
import { routeChart } from "@/lib/route-chart";
export const getStaticPaths = () => allStudies.map(s=>({params:{key:s.key},props:{study:s}}));
export const GET = ({props:{study}}:{props:{study:typeof allStudies[number]}}) =>
  routeChart(study.rows,frontierDate,{limit:study.limit,scope:study.label,tasks:study.rows[0].cells.length});
