"use client";

import { Chips, Choice } from "@/components/fields";
import type { SettingsProps } from "@/features/setup/product-section";
import {
  BUDGET_OPTIONS,
  FAMILY_OPTIONS,
  OLDEST,
  PLACE_OPTIONS,
  ROUND_LIMITS,
  WORK_OPTIONS,
} from "@/lib/run-settings";
import { SIMULATION_PRESETS, advancedValuesFromPreset } from "@/lib/simulation-config";
import type { PopulationMode } from "@/types/simulation";

const SIZES = (["small", "standard", "large"] as PopulationMode[]).map((key) => ({
  key,
  label: `${SIMULATION_PRESETS[key].populationSize.toLocaleString("en-US")} people`,
}));
const AGES = [18, 25, 30, 35, 40, 45, 50, 55, 60];

export function PeopleSection({ settings, change, errorFor }: SettingsProps) {
  const filtered = settings.ageMin > 18 || settings.ageMax < OLDEST
    || settings.work.length > 0 || settings.family.length > 0 || settings.budget.length > 0 || settings.places.length > 0;
  const ageError = errorFor("ageMin") ?? errorFor("ageMax");

  return (
    <section className="setupSection" aria-labelledby="people-title">
      <div className="sectionTop">
        <div>
          <h2 id="people-title">The people</h2>
          <p>Drawn to match Indian adults. Narrow them down if your product is only for some.</p>
        </div>
        {filtered ? (
          <button
            type="button"
            className="quietButton"
            onClick={() => change({ ageMin: 18, ageMax: OLDEST, work: [], family: [], budget: [], places: [] })}
          >
            Ask everybody
          </button>
        ) : null}
      </div>

      <Choice
        legend="How many"
        value={settings.population}
        options={SIZES}
        disabled={settings.fineTuning}
        hint={settings.fineTuning ? "Set under Fine tuning." : undefined}
        onChange={(population) =>
          change({
            population,
            rounds: Math.min(settings.rounds, ROUND_LIMITS[population]),
            advanced: advancedValuesFromPreset(population),
          })
        }
      />

      <div className="ageRow" role="group" aria-label="Age">
        <span className="groupLabel">Age</span>
        <label>
          <span>From</span>
          <select value={settings.ageMin} onChange={(event) => change({ ageMin: Number(event.target.value) })}>
            {AGES.map((age) => <option key={age} value={age}>{age}</option>)}
          </select>
        </label>
        <label>
          <span>To</span>
          <select value={settings.ageMax} onChange={(event) => change({ ageMax: Number(event.target.value) })}>
            {[...AGES.slice(1).map((age) => age - 1), OLDEST].map((age) => (
              <option key={age} value={age}>{age === OLDEST ? "any age" : age}</option>
            ))}
          </select>
        </label>
        {ageError ? <p className="fieldError">{ageError}</p> : null}
      </div>

      <Chips legend="Work" values={settings.work} options={WORK_OPTIONS} onChange={(work) => change({ work })} />
      <Chips legend="Youngest child" values={settings.family} options={FAMILY_OPTIONS} onChange={(family) => change({ family })} />
      <Chips legend="Household budget" values={settings.budget} options={BUDGET_OPTIONS} onChange={(budget) => change({ budget })} />
      <Chips legend="Lives in" values={settings.places} options={PLACE_OPTIONS} onChange={(places) => change({ places })} />
    </section>
  );
}
