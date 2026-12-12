import { routeChart } from "@/lib/route-chart";
import { studyDate } from "@/lib/study104";
import { study104Downloads } from "@/lib/study104-views";

export const getStaticPaths = () => study104Downloads.map(view => ({ params: { view: view.key }, props: { view } }));
export const GET = ({ props: { view } }: { props: { view: typeof study104Downloads[number] } }) =>
  routeChart(view.rows, studyDate, { limit: 32768, study104: true, tasks: view.n, scope: view.scope });
