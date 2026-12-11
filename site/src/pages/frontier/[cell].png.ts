import {frontierDate, frontierRows} from "@/lib/frontier";
import {routeChart} from "@/lib/route-chart";
export const getStaticPaths = () => frontierRows.map(row=>({params:{cell:row.cell},props:{model:row.model}}));
export const GET = ({props}:{props:{model:string}}) => routeChart(frontierRows,frontierDate,{highlight:props.model});
