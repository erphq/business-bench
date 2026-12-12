import { routeChart } from "@/lib/route-chart";
import { studyDate, studyRows } from "@/lib/study104";
import { study104Downloads } from "@/lib/study104-views";
import { studyOrderLabel, studyOrderPaths, type OrderedStudyProps } from "@/lib/study-order";

export const getStaticPaths = () => studyOrderPaths(studyRows, study104Downloads, "png");
export const GET = ({props:{order,view}}:{props:OrderedStudyProps}) =>
  routeChart(view.rows, studyDate, {
    limit:32768, study104:true, tasks:view.n, scope:view.scope, preserveOrder:true,
    caption:studyOrderLabel[order] + ". Ranks reflect completion across all models in this task group.",
  });
