import { studyCsvFor } from "@/lib/study104";
import { study104Downloads } from "@/lib/study104-views";

export const getStaticPaths = () => study104Downloads.map(view => ({ params: { view: view.key }, props: { view } }));
export const GET = ({ props: { view } }: { props: { view: typeof study104Downloads[number] } }) =>
  new Response(studyCsvFor(view.rows), { headers: { "Content-Type": "text/csv; charset=utf-8" } });
