import Link from "next/link";

import { ExampleLaunch } from "@/features/home/example-launch";
import { RecentRuns } from "@/features/runs/recent-runs";

const POINTS = [
  {
    title: "The people fit together",
    text: "Age, work, family and income are drawn together from Indian figures. Each person has their own habits, home and circle.",
  },
  {
    title: "The news has to travel",
    text: "Nobody knows the product on day one. People hear from adverts or from each other, repeat what struck them, buy and leave reviews.",
  },
  {
    title: "You can check every number",
    text: "Open any person to see who told them and why they decided as they did. Every result comes with a likely range.",
  },
] as const;

export default function HomePage() {
  return (
    <div className="page homePage">
      <section className="hero">
        <div>
          <h1>Try your product on a crowd before you launch it</h1>
          <p>
            Describe a product. Up to 5,000 simulated people hear about it, talk it over and decide whether to buy. You see who, when and why.
          </p>
          <div className="buttonRow">
            <Link className="button buttonBig" href="/simulate">New simulation</Link>
            <Link className="button buttonBig buttonPlain" href="/runs">Your runs</Link>
          </div>
        </div>
        <ExampleLaunch />
      </section>

      <RecentRuns />

      <section className="homeBlock homePoints" aria-label="How it works">
        {POINTS.map((point) => (
          <div key={point.title}>
            <h2>{point.title}</h2>
            <p>{point.text}</p>
          </div>
        ))}
      </section>
    </div>
  );
}
