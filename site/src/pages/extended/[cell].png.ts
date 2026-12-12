import {frontierDate, extendedRows} from "@/lib/frontier";
import {routeChart} from "@/lib/route-chart";
export const getStaticPaths = () => extendedRows.map(row=>({params:{cell:row.cell},props:{model:row.model}}));
export const GET = ({props}:{props:{model:string}}) => routeChart(extendedRows,frontierDate,{limit:32768,highlight:props.model});
