import { routeChart } from "@/lib/route-chart";
import { studyDate, studyRows, taskCount, type StudyRow } from "@/lib/study104";
import { study104Views } from "@/lib/study104-views";

export function getStaticPaths() {
  return [
    ...studyRows.map(({ id, model }) => ({
      params: { id }, props: { rows: studyRows, tasks: taskCount, highlight: model },
    })),
    ...study104Views(studyRows).filter(view => view.kind !== "all").map(({ id, rows, label, n }) => ({
      params: { id: "group-" + id }, props: { rows, tasks: n, scope: label },
    })),
  ];
}

type Props = { rows: StudyRow[]; tasks: number; highlight?: string; scope?: string };
export const GET = ({ props: { rows, ...options } }: { props: Props }) =>
  routeChart(rows, studyDate, { ...options, limit: 32768, study104: true, preview: true });
