import { matchups, matchupCsv, type Matchup } from "@/lib/matchups";

export function getStaticPaths() {
  return matchups.map(pair => ({ params: { pair: pair.slug }, props: pair }));
}

export function GET({ props }: { props: Matchup }) {
  return new Response(matchupCsv(props), { headers: { "Content-Type": "text/csv; charset=utf-8" } });
}
