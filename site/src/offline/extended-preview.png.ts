import {frontierDate, extendedRows} from "@/lib/frontier";
import {routeChart} from "@/lib/route-chart";
export const GET = () => routeChart(extendedRows,frontierDate,{limit:32768,preview:true});
