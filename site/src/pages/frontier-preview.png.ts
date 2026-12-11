import {frontierDate, frontierRows} from "@/lib/frontier";
import {routeChart} from "@/lib/route-chart";
export const GET = () => routeChart(frontierRows,frontierDate,{preview:true});
