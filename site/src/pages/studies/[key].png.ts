import { filteredStudies, frontierDate } from "@/lib/frontier";
import { routeChart } from "@/lib/route-chart";
export const getStaticPaths = () => filteredStudies.map(s=>({params:{key:s.key},props:{study:s}}));
export const GET = ({props:{study}}:{props:{study:typeof filteredStudies[number]}}) =>
  routeChart(study.rows,frontierDate,{scope:study.label,tasks:study.rows[0].cells.length});
