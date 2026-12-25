/** Where each person stands on the population map. Pure functions, no canvas here. */

export interface Spot {
  x: number;
  y: number;
}

export interface GroupLabel {
  text: string;
  count: number;
  x: number;
  y: number;
}

export interface MapLayout {
  spots: Spot[];
  labels: GroupLabel[];
  dot: number;
}

const GOLDEN_ANGLE = Math.PI * (3 - Math.sqrt(5));
const LABEL_SPACE = 38;
const GAP = 18;
/** Widest dot spacing. Small populations get large dots so they fill the screen. */
const MAX_SPACING = 23;
const MAX_COLUMN_STEP = 13;

/** Radius of a sunflower-packed disc of `count` dots, in units of dot spacing. */
function discRadius(count: number): number {
  return Math.sqrt(count) * 0.62 + 0.6;
}

function splitIntoRows(radii: number[], rows: number): number[][] {
  const total = radii.reduce((sum, radius) => sum + radius, 0);
  const result: number[][] = [[]];
  let filled = 0;
  radii.forEach((radius, index) => {
    const row = result[result.length - 1];
    // Start a new row once this one holds its share of the total width.
    if (row.length && result.length < rows && filled + radius / 2 > (total / rows) * result.length) {
      result.push([index]);
    } else {
      row.push(index);
    }
    filled += radius;
  });
  return result;
}

/** One disc of dots per group, all at the same density so sizes can be compared. */
export function layoutGroups(
  codes: number[],
  labels: string[],
  width: number,
  height: number,
): MapLayout {
  const members = labels.map((): number[] => []);
  codes.forEach((code, person) => members[code].push(person));
  const shown = labels.map((_, group) => group).filter((group) => members[group].length);
  const radii = shown.map((group) => discRadius(members[group].length));

  let best = { spacing: 0, rows: [[]] as number[][] };
  for (let count = 1; count <= shown.length; count += 1) {
    const rows = splitIntoRows(radii, count);
    const widest = Math.max(
      ...rows.map((row) => {
        const room = width - GAP * (row.length + 1);
        return row.reduce((sum, item) => sum + 2 * radii[item], 0) / Math.max(1, room);
      }),
    );
    const tall = rows.reduce((sum, row) => sum + 2 * Math.max(...row.map((item) => radii[item])), 0);
    const roomY = height - rows.length * LABEL_SPACE - GAP;
    const spacing = roomY > 0 ? Math.min(MAX_SPACING, 1 / widest, roomY / tall) : 0;
    if (spacing > best.spacing) best = { spacing, rows };
  }

  const { spacing, rows } = best;
  const spots: Spot[] = new Array(codes.length);
  const groupLabels: GroupLabel[] = [];
  const rowHeights = rows.map(
    (row) => 2 * spacing * Math.max(0, ...row.map((item) => radii[item])) + LABEL_SPACE,
  );
  let top = (height - rowHeights.reduce((sum, value) => sum + value, 0)) / 2;
  rows.forEach((row, rowIndex) => {
    const rowWidth = row.reduce((sum, item) => sum + 2 * radii[item] * spacing, 0);
    const gap = (width - rowWidth) / (row.length + 1);
    let left = gap;
    row.forEach((item) => {
      const radius = radii[item] * spacing;
      const centre = { x: left + radius, y: top + LABEL_SPACE + (rowHeights[rowIndex] - LABEL_SPACE) / 2 };
      members[shown[item]].forEach((person, order) => {
        const distance = 0.62 * spacing * Math.sqrt(order + 0.5);
        spots[person] = {
          x: centre.x + Math.cos(order * GOLDEN_ANGLE) * distance,
          y: centre.y + Math.sin(order * GOLDEN_ANGLE) * distance,
        };
      });
      groupLabels.push({
        text: labels[shown[item]],
        count: members[shown[item]].length,
        x: centre.x,
        y: centre.y - radius - 12,
      });
      left += 2 * radius + gap;
    });
    top += rowHeights[rowIndex];
  });
  return { spots, labels: groupLabels, dot: Math.max(1.1, Math.min(7, spacing * 0.4)) };
}

/** Everybody placed left to right by chance of buying, stacked where they overlap. */
export function layoutByInterest(
  intents: number[],
  top: number,
  width: number,
  height: number,
): MapLayout & { ticks: { x: number; value: number }[]; base: number } {
  const left = 34;
  const right = width - 34;
  const base = height - 42;
  const room = base - 24;
  let step = Math.min(MAX_COLUMN_STEP, (right - left) / 12);
  let columns: number[][] = [];
  for (; step > 1.6; step *= 0.92) {
    const count = Math.max(1, Math.floor((right - left) / step));
    columns = Array.from({ length: count }, () => []);
    intents.forEach((value, person) => {
      const position = Math.min(0.9999, Math.max(0, value / top));
      columns[Math.floor(position * count)].push(person);
    });
    if (Math.max(...columns.map((column) => column.length)) * step <= room) break;
  }
  const spots: Spot[] = new Array(intents.length);
  const pitch = Math.min(step, room / Math.max(1, ...columns.map((column) => column.length)));
  columns.forEach((column, index) => {
    const x = left + ((index + 0.5) / columns.length) * (right - left);
    column.forEach((person, order) => {
      spots[person] = { x, y: base - 6 - (order + 0.5) * pitch };
    });
  });
  const ticks = [0, 0.25, 0.5, 0.75, 1].map((part) => ({
    x: left + part * (right - left),
    value: part * top,
  }));
  return { spots, labels: [], dot: Math.max(1, pitch * 0.42), ticks, base };
}

const RING_LABELS = ["Saw an advert", "Told by them", "2 steps away", "3 steps away"];

/** Rings around the adverts: each ring is one more person between the advert and you. */
export function layoutBySteps(
  steps: (number | null)[],
  width: number,
  height: number,
): MapLayout & { rings: { x: number; y: number; radius: number }[] } {
  const furthest = RING_LABELS.length;
  const rings: number[][] = Array.from({ length: furthest + 1 }, () => []);
  const never: number[] = [];
  steps.forEach((step, person) => (step === null ? never : rings[Math.min(step, furthest)]).push(person));
  const last = rings.reduce((found, ring, index) => (ring.length ? index : found), 0);

  // People who never heard wait in a block at the side, or below on a narrow map.
  const wide = width > 560;
  const asideWidth = wide ? Math.min(width * 0.24, 210) : width;
  const asideHeight = wide ? height : Math.min(height * 0.24, 130);
  const roomX = wide ? width - asideWidth : width;
  const roomY = wide ? height : height - asideHeight;
  const centre = { x: roomX / 2, y: roomY / 2 + 6 };
  const outer = Math.max(40, Math.min(roomX, roomY) / 2 - 20);

  // Each band gets area in proportion to its people, plus a gap that keeps rings apart.
  const gap = Math.min(20, outer * 0.075);
  const usable = outer - gap * last;
  const heard = rings.reduce((sum, ring) => sum + ring.length, 0) || 1;
  let spacing = MAX_SPACING;
  const widths = (space: number) => {
    let inner = 0;
    return rings.slice(0, last + 1).map((ring, index) => {
      const start = index ? inner + gap : 0;
      const end = Math.max(Math.sqrt(start ** 2 + (ring.length * space ** 2) / Math.PI), start + (ring.length ? space : 0));
      inner = end;
      return [start, end] as const;
    });
  };
  spacing = Math.min(spacing, Math.sqrt((Math.PI * usable ** 2) / heard) * 1.02);
  while (spacing > 1.2 && widths(spacing)[last][1] > outer) spacing *= 0.96;
  const bands = widths(spacing);

  const spots: Spot[] = new Array(steps.length);
  const labels: GroupLabel[] = [];
  bands.forEach(([start, end], index) => {
    rings[index].forEach((person, order) => {
      const share = (order + 0.5) / rings[index].length;
      const distance = Math.sqrt(start ** 2 + share * (end ** 2 - start ** 2));
      const angle = order * GOLDEN_ANGLE;
      spots[person] = { x: centre.x + Math.cos(angle) * distance, y: centre.y + Math.sin(angle) * distance };
    });
    if (rings[index].length) {
      labels.push({
        text: index < furthest ? RING_LABELS[index] : `${furthest} steps or more`,
        count: rings[index].length,
        x: centre.x,
        // The outermost ring is named at the bottom, where the inner names leave room.
        y: !index ? centre.y + 8 : index === last && last > 1 ? centre.y + (start + end) / 2 + 12 : centre.y - (start + end) / 2 + 12,
      });
    }
  });

  if (never.length) {
    const box = wide
      ? { x: roomX + 6, y: 64, width: asideWidth - 26, height: height - 100 }
      : { x: 24, y: roomY + 44, width: width - 48, height: asideHeight - 56 };
    const cell = Math.min(spacing, Math.sqrt((box.width * box.height) / never.length) * 0.94);
    const columns = Math.max(1, Math.floor(box.width / cell));
    const rows = Math.ceil(never.length / columns);
    const used = Math.min(columns, never.length) * cell;
    const left = box.x + (box.width - used) / 2;
    const top = wide ? box.y + Math.max(0, (box.height - rows * cell) / 2) : box.y;
    never.forEach((person, order) => {
      spots[person] = { x: left + ((order % columns) + 0.5) * cell, y: top + (Math.floor(order / columns) + 0.5) * cell };
    });
    labels.push({ text: "Never heard", count: never.length, x: box.x + box.width / 2, y: top - 10 });
  }
  return {
    spots,
    labels,
    dot: Math.max(1, Math.min(7, spacing * 0.36)),
    rings: bands.slice(1).map(([start]) => ({ ...centre, radius: start - gap / 2 })),
  };
}
