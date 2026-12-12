import { studyCsvFor, studyRows } from "@/lib/study104";
import { study104Downloads } from "@/lib/study104-views";
import { studyOrderPaths, type OrderedStudyProps } from "@/lib/study-order";

export const getStaticPaths = () => studyOrderPaths(studyRows, study104Downloads, "csv");
export const GET = ({props}: {props:OrderedStudyProps}) =>
  new Response(studyCsvFor(props.view.rows), {headers:{"Content-Type":"text/csv; charset=utf-8"}});
