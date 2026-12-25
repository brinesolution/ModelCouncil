"use client";

import { useEffect, useMemo, useRef } from "react";

import { PopulationCanvas } from "@/features/population/population-canvas";
import { exampleLaunch } from "@/lib/demo-population";

const PEOPLE = 420;
const ROUNDS = 22;
const ROUND_MS = 650;
const PAUSE_ROUNDS = 4;

/** An example launch on a loop. Its data is made up and labelled as an example. */
export function ExampleLaunch() {
  const people = useMemo(() => exampleLaunch(PEOPLE, ROUNDS), []);
  const clock = useRef(0);

  useEffect(() => {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      clock.current = ROUNDS;
      return;
    }
    let frame = 0;
    const started = performance.now();
    const step = (now: number) => {
      clock.current = Math.min(ROUNDS, ((now - started) / ROUND_MS) % (ROUNDS + PAUSE_ROUNDS));
      frame = requestAnimationFrame(step);
    };
    frame = requestAnimationFrame(step);
    return () => cancelAnimationFrame(frame);
  }, []);

  return (
    <figure className="example">
      <PopulationCanvas people={people} clock={clock} label="Example animation: news of a product spreading through four towns, and some people buying it" />
      <figcaption>
        <ul>
          <li className="mapUnheard"><i aria-hidden="true" />Not heard yet</li>
          <li className="mapHeard"><i aria-hidden="true" />Heard of it</li>
          <li className="mapBought"><i aria-hidden="true" />Bought it</li>
        </ul>
        <span>Example, not a real run</span>
      </figcaption>
    </figure>
  );
}
