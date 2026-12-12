import { comparisonCsv, groups } from "@/lib/model-comparison";

export function getStaticPaths() {
  return groups.map(({id}) => ({ params: { group: id } }));
}

export function GET({ params }: { params: { group: string } }) {
  return new Response(comparisonCsv(params.group), { headers: { "Content-Type": "text/csv; charset=utf-8" } });
}
