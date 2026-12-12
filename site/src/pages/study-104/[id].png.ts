import { studyRows, studyDate, taskCount } from "@/lib/study104";
import { routeChart } from "@/lib/route-chart";
export const getStaticPaths = () => studyRows.map(row=>({params:{id:row.id},props:{model:row.model}}));
export const GET = ({props}:{props:{model:string}}) => routeChart(studyRows,studyDate,{limit:32768,tasks:taskCount,highlight:props.model});
