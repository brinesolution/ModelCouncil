import { RangeLine } from "@/features/charts/range-line";
import { BILLING } from "@/lib/labels";
import { axisTop, rangeText, rupees, sharePercent } from "@/lib/launch-format";
import { whoAnswered } from "@/lib/model-choice";
import type { OutcomeRange, SimulationRunResponse } from "@/types/results";

function pair(range?: OutcomeRange): [number, number] | null {
  return range ? [range.low, range.high] : null;
}

/** The answer first: what the product is, and how the launch went. */
export function RunHeader({ result }: { result: SimulationRunResponse }) {
  const { market, evaluation, ranges, summary, audience, rival } = result;
  if (!market || !evaluation) return null;
  const heard = summary.final_aware_share ?? 0;
  const bought = summary.final_buyer_share ?? 0;
  const intent = summary.final_mean_purchase_intent;
  const top = axisTop(Math.max(intent, bought, ranges?.intent.high ?? 0, ranges?.buyers.high ?? 0));
  const count = (share: number) => Math.round(share * summary.population_size).toLocaleString("en-US");

  const figures = [
    {
      label: "Bought it", value: bought, range: ranges?.buyers, top, tone: "toneBought",
      note: `${count(bought)} of ${summary.population_size.toLocaleString("en-US")} people within ${market.window_days} days`,
    },
    {
      label: "Would buy", value: intent, range: ranges?.intent, top, tone: "toneBought",
      note: "Average chance of buying within three months of hearing about it",
    },
    {
      label: "Heard of it", value: heard, range: ranges?.aware, top: 1, tone: "toneHeard",
      note: `${market.aware_from_advertising.toLocaleString("en-US")} from adverts, ${market.aware_from_people.toLocaleString("en-US")} from other people`,
    },
  ];
  const facts: [string, string][] = [
    ["Answered by", whoAnswered(evaluation.source, evaluation.provider, evaluation.model)],
    ["People", `${summary.population_size.toLocaleString("en-US")}${audience?.description.length ? `, ${audience.description.join(", ")}` : ", all Indian adults"}`],
  ];
  if (evaluation.price_inr != null) facts.push(["Price", `${rupees(evaluation.price_inr)}${BILLING[result.billing_cadence] ?? ""}`]);
  if (rival) facts.push(["Rival", `${rival.name}${rival.price != null ? `, ${rupees(rival.price)}` : ""}`]);
  if (market.average_review_stars != null) {
    facts.push(["Reviews", `${market.average_review_stars.toFixed(1)} of 5 from ${market.review_count} ${market.review_count === 1 ? "buyer" : "buyers"}`]);
  }
  if (market.monthly && market.cancelled_count !== undefined) {
    facts.push(["Cancelled", `${market.cancelled_count.toLocaleString("en-US")} of ${count(bought)} buyers`]);
  }

  return (
    <section className="panel runHeader" aria-labelledby="run-title">
      <div className="runTitle">
        <h1 id="run-title">{result.product_name}</h1>
        {evaluation.product_summary ? <p>{evaluation.product_summary}</p> : null}
      </div>
      <dl className="runFacts">
        {facts.map(([name, value]) => <div key={name}><dt>{name}</dt><dd>{value}</dd></div>)}
      </dl>

      {evaluation.source !== "llm" ? (
        <p className="notice noticeWarn" role="note">
          <strong>Do not judge a product by this run.</strong>{" "}
          {evaluation.note ?? "Fixed rules answered instead of an AI. They match keywords and do not understand the pitch."}
        </p>
      ) : null}

      <div className="runFigures">
        {figures.map((figure) => (
          <div key={figure.label} className="runFigure">
            <span>{figure.label}</span>
            <strong>{sharePercent(figure.value)}</strong>
            <RangeLine value={figure.value} range={pair(figure.range)} top={figure.top} tone={figure.tone} />
            {figure.range ? <em>Likely {rangeText(figure.range)}</em> : null}
            <small>{figure.note}</small>
          </div>
        ))}
      </div>
      <p className="hint">
        {ranges
          ? `The likely range covers 90% of ${ranges.runs} repeats with other people and other luck. It does not show how far the simulation is from the real market, which has not been checked.`
          : "The launch was not repeated, so there is no range for this run."}
      </p>
    </section>
  );
}
