export const MAX_SEED = 2_147_483_647;

/** A seed the user did not choose: every run then asks the model afresh. */
export function randomSeed(random: () => number = Math.random): number {
  return Math.floor(random() * (MAX_SEED + 1));
}

/** Small shares need a decimal: 1.2% and 0.6% must not both read as 1%. */
export function sharePercent(value: number): string {
  const percent = Math.max(0, Math.min(1, value)) * 100;
  return `${percent.toFixed(percent > 0 && percent < 9.95 ? 1 : 0)}%`;
}

export function rangeText(range: { low: number; high: number }): string {
  return `${sharePercent(range.low)} to ${sharePercent(range.high)}`;
}

/** Replay times now span weeks, so minutes stop being readable. */
export function simulatedTime(minutes: number): string {
  if (minutes < 60) return `${minutes} simulated minutes`;
  if (minutes < 2880) return `${Math.round(minutes / 60)} simulated hours`;
  return `Day ${Math.round(minutes / 1440)}`;
}

/** Smallest round axis top that holds the data. */
export function axisTop(maximum: number): number {
  const steps = [0.02, 0.05, 0.1, 0.15, 0.2, 0.3, 0.4, 0.5, 0.6, 0.8, 1];
  return steps.find((step) => maximum <= step) ?? 1;
}

/** "₹1.47 crore" for sums that are too long to read digit by digit. */
export function bigRupees(value: number): string {
  if (value >= 1e7) return `₹${Number((value / 1e7).toPrecision(3)).toLocaleString("en-IN")} crore`;
  if (value >= 1e5) return `₹${Number((value / 1e5).toPrecision(3)).toLocaleString("en-IN")} lakh`;
  return rupees(Number(value.toPrecision(3)));
}

export function rupees(value: number): string {
  return `₹${Math.round(value).toLocaleString("en-IN")}`;
}
