import sharp from "sharp";
import { deskTasks, buildTasks, processTasks } from "@/lib/data";

// A task description or unscored case must never inherit a campaign's results.
export async function GET() {
  const tracks = [
    [deskTasks().length, "File tasks"],
    [buildTasks().length, "App-building tasks"],
    [processTasks().length, "ERP workflows"],
  ];
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="630" font-family="Arial,sans-serif" fill="#152337">
    <rect width="1200" height="630" fill="#fff"/>
    <rect x="64" y="54" width="46" height="46" fill="#16161a" rx="9"/>
    <path d="M77 90v-12 M87 90V69 M97 90V64" stroke="white" stroke-width="6"/>
    <path d="M87 90V69" stroke="#5b93ec" stroke-width="6"/>
    <text x="126" y="90" font-size="39" font-family="Georgia,serif" font-weight="bold">Business Bench</text>
    <text x="1136" y="86" text-anchor="end" fill="#516077" font-size="25">businessbench.org</text>
    <text x="60" y="240" font-size="77" letter-spacing="-2" font-family="Georgia,serif">Business task library</text>
    <text x="64" y="306" font-size="30" fill="#43546d">Explore the files, instructions and checks behind the benchmark.</text>
    ${tracks.map(([count,label],i) => `<g transform="translate(${64 + i*364},393)">
      <path d="M0 0H344" stroke="#6037bc" stroke-width="4"/>
      <text y="95" font-size="74" font-weight="bold">${count}</text>
      <text y="146" font-size="28" fill="#43546d">${label}</text>
    </g>`).join("")}
  </svg>`;
  const png = await sharp(Buffer.from(svg)).png().toBuffer();
  return new Response(new Uint8Array(png), { headers: { "Content-Type": "image/png" } });
}
