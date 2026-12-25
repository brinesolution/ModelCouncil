"use client";

import { Field, Tick } from "@/components/fields";
import type { SettingsProps } from "@/features/setup/product-section";
import { ROUND_LIMITS } from "@/lib/run-settings";
import { advancedValuesFromPreset, type AdvancedUiValues } from "@/lib/simulation-config";

const ADVANCED: { key: keyof AdvancedUiValues; label: string; hint: string }[] = [
  { key: "populationSize", label: "People", hint: "2 to 5,000" },
  { key: "baseK", label: "People each one knows", hint: "1 to 128, about" },
  { key: "maxChats", label: "Most talks a person has in one step", hint: "1 to 8" },
  { key: "initiatorPercent", label: "People who start a talk, in %", hint: "Share of people in each step" },
  { key: "weakTiePercent", label: "Contacts from outside the circle, in %", hint: "How easily news jumps between groups" },
];

export function TuningSection({ settings, change, errorFor }: SettingsProps) {
  const problem = errorFor("advanced");
  const limit = settings.fineTuning ? 100 : ROUND_LIMITS[settings.population];
  return (
    <details className="setupSection tuning" open={settings.fineTuning || settings.seed !== "" || undefined}>
      <summary>
        <h2>Fine tuning</h2>
        <span>Repeat an earlier run, or change how the simulation works inside</span>
      </summary>
      <div className="fieldGrid">
        <Field label="Seed" hint="Leave empty for new people every run. Type an earlier seed to repeat that run." error={errorFor("seed")}>
          {(ids) => <input {...ids} name="seed" inputMode="numeric" placeholder="New every run" value={settings.seed} onChange={(event) => change({ seed: event.target.value })} />}
        </Field>
        <Field label="Steps in the launch" hint={`1 to ${limit}. More steps follow the launch in finer detail.`} error={errorFor("rounds")}>
          {(ids) => <input {...ids} name="rounds" type="number" min={1} max={limit} value={settings.rounds} onChange={(event) => change({ rounds: Number(event.target.value) })} />}
        </Field>
      </div>
      <Tick
        label="Change the inner settings"
        hint="For testing the simulation itself. The defaults suit most products."
        checked={settings.fineTuning}
        onChange={(fineTuning) =>
          change({
            fineTuning,
            advanced: advancedValuesFromPreset(settings.population),
            rounds: Math.min(settings.rounds, fineTuning ? 100 : ROUND_LIMITS[settings.population]),
          })
        }
      />
      {settings.fineTuning ? (
        <div className="fieldGrid">
          {ADVANCED.map((item) => (
            <Field key={item.key} label={item.label} hint={item.hint}>
              {(ids) => (
                <input
                  {...ids}
                  name={item.key}
                  type="number"
                  value={settings.advanced[item.key]}
                  onChange={(event) => change({ advanced: { ...settings.advanced, [item.key]: Number(event.target.value) } })}
                />
              )}
            </Field>
          ))}
          {problem ? <p className="fieldError fieldWide">{problem}</p> : null}
        </div>
      ) : null}
    </details>
  );
}
