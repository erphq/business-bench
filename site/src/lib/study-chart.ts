export const studyChartWidths = [800, 1200, 1920];
export const studyChartSrcset = studyChartWidths
  .map(width => `/study-104/chart/${width}.webp ${width}w`)
  .join(", ");
