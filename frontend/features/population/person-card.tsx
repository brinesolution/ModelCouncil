import { sharePercent } from "@/lib/launch-format";
import { pathTo, personName, toldBy } from "@/lib/launch-replay";
import type { PeopleData } from "@/types/results";

const REASONS: Record<string, string> = {
  need: "whether they need it",
  price: "the price",
  usefulness: "how useful it looks",
  quality: "its quality",
  trust: "whether they believe the claims",
  novelty: "how new it is",
  privacy: "privacy",
};

function children(age: number | null): string {
  if (age === null) return "No children";
  if (age === 0) return "Has a baby under 1";
  if (age < 18) return `Youngest child is ${age}`;
  return "Grown-up children";
}

interface PersonCardProps {
  people: PeopleData;
  person: number;
  dayOf: (round: number) => number;
  onSelect: (person: number | null) => void;
}

export function PersonCard({ people, person, dayOf, onSelect }: PersonCardProps) {
  const heard = people.heard_round[person];
  const teller = people.heard_from[person];
  const bought = people.bought_round[person];
  const reason = people.reason_codes[person];
  const quote = people.quotes[person];
  const told = toldBy(people, person).length;
  const talks = people.talks.reduce(
    (sum, flat) => sum + flat.filter((other) => other === person).length,
    0,
  );
  const place = people.groupings.find((item) => item.name === "Place");
  const budget = people.groupings.find((item) => item.name === "Budget");
  const first = people.first_intents?.[person];
  const steps = pathTo(people, person).length - 1;
  const cancelled = people.cancelled?.includes(person);

  return (
    <div className="personCard" aria-live="polite">
      <div className="personCardTop">
        <h3>{personName(people, person)}</h3>
        <button type="button" className="quietButton" onClick={() => onSelect(null)}>Close</button>
      </div>
      <p>
        {children(people.child_ages[person])}
        {place ? `, ${place.labels[place.codes[person]].toLowerCase()}` : ""}
        {budget ? `, ${budget.labels[budget.codes[person]].toLowerCase()} of budgets` : ""}
      </p>
      {quote ? <blockquote>“{quote}”</blockquote> : null}
      <dl>
        <div>
          <dt>Chance of buying</dt>
          <dd>
            {sharePercent(people.intents[person])}
            {first !== undefined && heard !== null && Math.abs(first - people.intents[person]) >= 0.005
              ? `, was ${sharePercent(first)} at first`
              : ""}
          </dd>
        </div>
        {reason !== null ? (
          <div><dt>Decided by</dt><dd>{REASONS[people.reasons[reason]] ?? people.reasons[reason]}</dd></div>
        ) : null}
        <div>
          <dt>Heard about it</dt>
          <dd>
            {heard === null ? "Never" : `${heard === 0 ? "At launch" : `Day ${dayOf(heard)}`}, `}
            {heard === null ? null : teller === null || teller < 0 ? "from an advert" : (
              <>from <button type="button" className="textButton" onClick={() => onSelect(teller)}>{personName(people, teller)}</button></>
            )}
            {steps > 1 ? `, ${steps} steps from an advert` : ""}
          </dd>
        </div>
        <div><dt>Conversations</dt><dd>{talks}{told ? `, and was first to tell ${told}` : ""}</dd></div>
        <div>
          <dt>Bought it</dt>
          <dd>
            {bought === null
              ? "No"
              : `Day ${dayOf(bought)}, ${people.satisfied[person] ? "and is happy with it" : "and regrets it"}${cancelled ? ", then cancelled" : ""}`}
          </dd>
        </div>
      </dl>
    </div>
  );
}
