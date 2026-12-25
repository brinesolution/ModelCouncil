/** A value with its likely range on a shared scale that starts at zero. */
export function RangeLine({
  value,
  range,
  top,
  tone = "toneBought",
}: {
  value: number;
  range: [number, number] | null;
  top: number;
  tone?: string;
}) {
  const place = (share: number) => `${Math.max(0, Math.min(1, share / top)) * 100}%`;
  return (
    <span className={`rangeLine ${tone}`} aria-hidden="true">
      {range ? <i className="rangeSpan" style={{ left: place(range[0]), width: `calc(${place(range[1])} - ${place(range[0])})` }} /> : null}
      <i className="rangeDot" style={{ left: place(value) }} />
    </span>
  );
}
