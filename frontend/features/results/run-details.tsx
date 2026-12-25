"use client";

import { DIALOGUE, TIMING } from "@/lib/labels";
import { rangeText, rupees, sharePercent } from "@/lib/launch-format";
import { peopleRows, toCsv } from "@/lib/launch-stats";
import { ADDED_COST, durationText, whoAnswered } from "@/lib/model-choice";
import type { SimulationRunResponse } from "@/types/results";

function fileName(product: string, what: string): string {
  const safe = product.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 40) || "run";
  return `${safe}-${what}.csv`;
}

function save(name: string, text: string) {
  // The mark at the start makes Excel read the file as UTF-8.
  const url = URL.createObjectURL(new Blob(["\ufeff", text], { type: "text/csv;charset=utf-8" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  URL.revokeObjectURL(url);
}

export function RunDetails({ result, dayOf }: { result: SimulationRunResponse; dayOf: (round: number) => number }) {
  const { evaluation, market, dialogue_stats: written, timeline, people } = result;
  const segments = result.segments ?? [];
  const byModel = evaluation?.source === "llm";
  const wrote = written.llm_rendered;
  const cost = (evaluation?.estimated_cost_usd ?? 0) + written.estimated_cost_usd;

  const rows: [string, string][] = [
    ["Answered by", evaluation ? whoAnswered(evaluation.source, evaluation.provider, evaluation.model) : "Not known"],
  ];
  if (evaluation && byModel) {
    rows.push([
      "Asked one by one",
      `${evaluation.direct_consumers.toLocaleString("en-US")} people${evaluation.matched_consumers ? `, ${evaluation.matched_consumers.toLocaleString("en-US")} more matched to the most similar of them` : ""}`,
    ]);
    if (evaluation.typical_price_inr) rows.push(["Price of similar products", `About ${rupees(evaluation.typical_price_inr)}, by the model's own estimate`]);
    if (evaluation.target_groups.length) rows.push(["Seen as made for", evaluation.target_groups.join(", ")]);
    rows.push(["Time to answer", evaluation.from_saved_replies ? "None, this seed's saved answers were used again" : durationText(evaluation.elapsed_ms / 1000)]);
    rows.push(["Cost", evaluation.provider === "ollama" ? "Free, on this computer" : ADDED_COST[evaluation.provider ?? ""] ?? `About $${cost.toFixed(3)}`]);
  }
  rows.push(["Conversations", `${result.summary.conversation_count.toLocaleString("en-US")}, ${wrote.toLocaleString("en-US")} written out by the AI`]);
  if (byModel) rows.push(["Written out", DIALOGUE[result.dialogue_mode] ?? result.dialogue_mode]);
  if (market) {
    rows.push(["Launch", `${market.window_days} days in ${result.rounds} steps`]);
    if (market.advert_timing) rows.push(["Adverts", TIMING[market.advert_timing] ?? market.advert_timing]);
  }
  rows.push(["Contacts", `About ${Math.round(result.network.metrics.mean_degree)} per person`]);
  rows.push(["Seed", String(result.seed)]);

  function savePeople() {
    if (people) save(fileName(result.product_name, "people"), toCsv(peopleRows(result, people, dayOf)));
  }

  function saveTimeline() {
    save(
      fileName(result.product_name, "timeline"),
      toCsv([
        ["step", "day", "heard_of_it", "bought_it", "chance_of_buying", "conversations"],
        ...timeline.map((point) => [
          point.round, dayOf(point.round), point.aware_share ?? null, point.buyer_share ?? null, point.mean_purchase_intent, point.conversation_count,
        ]),
      ]),
    );
  }

  return (
    <section className="panel" id="details" aria-labelledby="details-title">
      <div className="sectionTop">
        <div>
          <h2 id="details-title">How this run was made</h2>
          <p>Use the same product, settings and seed to get this run again.</p>
        </div>
        <div className="buttonRow">
          {people ? <button type="button" className="button buttonPlain" onClick={savePeople}>Download people (CSV)</button> : null}
          <button type="button" className="button buttonPlain" onClick={saveTimeline}>Download days (CSV)</button>
        </div>
      </div>
      <dl className="detailList">
        {rows.map(([name, value]) => <div key={name}><dt>{name}</dt><dd>{value}</dd></div>)}
      </dl>
      <details className="numbers">
        <summary>Show every number as a table</summary>
        <div className="tableScroll">
          <table className="plainTable">
            <thead><tr><th scope="col">Day</th><th scope="col">Heard of it</th><th scope="col">Bought it</th><th scope="col">Would buy</th><th scope="col">Conversations</th></tr></thead>
            <tbody>
              {timeline.map((point) => (
                <tr key={point.round}>
                  <th scope="row">{point.round === 0 ? "Launch" : dayOf(point.round)}</th>
                  <td>{sharePercent(point.aware_share ?? 0)}</td>
                  <td>{sharePercent(point.buyer_share ?? 0)}</td>
                  <td>{sharePercent(point.mean_purchase_intent)}</td>
                  <td>{point.conversation_count.toLocaleString("en-US")}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {segments.length ? (
            <table className="plainTable">
              <thead><tr><th scope="col">Group</th><th scope="col">People</th><th scope="col">Would buy</th><th scope="col">Likely range</th><th scope="col">Heard of it</th><th scope="col">Bought it</th></tr></thead>
              <tbody>
                {segments.map((segment) => (
                  <tr key={`${segment.dimension}-${segment.label}`}>
                    <th scope="row">{segment.dimension}: {segment.label}</th>
                    <td>{segment.size.toLocaleString("en-US")}</td>
                    <td>{sharePercent(segment.mean_intent)}</td>
                    <td>{rangeText({ low: segment.intent_low, high: segment.intent_high })}</td>
                    <td>{sharePercent(segment.aware_share)}</td>
                    <td>{sharePercent(segment.buyer_share)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : null}
        </div>
      </details>
    </section>
  );
}
