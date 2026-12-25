"use client";

import { Choice, Field } from "@/components/fields";
import type { SettingsProps } from "@/features/setup/product-section";
import type { AdvertTiming, WordOfMouth } from "@/types/simulation";

const LENGTHS = [
  { days: 30, label: "1 month" },
  { days: 90, label: "3 months" },
  { days: 180, label: "6 months" },
  { days: 365, label: "1 year" },
];
const TIMING: { key: AdvertTiming; label: string }[] = [
  { key: "steady", label: "Evenly" },
  { key: "burst", label: "Big start" },
  { key: "build", label: "Slow build-up" },
];
const TALK: { key: WordOfMouth; label: string }[] = [
  { key: "quiet", label: "Quiet" },
  { key: "normal", label: "Normal" },
  { key: "lively", label: "Lively" },
];

export function LaunchSection({ settings, change, errorFor }: SettingsProps) {
  const days = LENGTHS.some((item) => item.days === settings.launchDays)
    ? LENGTHS
    : [...LENGTHS, { days: settings.launchDays, label: `${settings.launchDays} days` }];
  return (
    <section className="setupSection" aria-labelledby="launch-title">
      <div className="sectionTop">
        <div>
          <h2 id="launch-title">The launch</h2>
          <p>Nobody knows the product on day one. They hear from adverts or from each other.</p>
        </div>
      </div>
      <Choice
        legend="Follow it for"
        value={String(settings.launchDays)}
        options={days.map((item) => ({ key: String(item.days), label: item.label }))}
        onChange={(value) => change({ launchDays: Number(value) })}
      />
      <Field
        label={`Adverts reach ${settings.advertPercent}% of people`}
        hint={settings.advertPercent === 0 ? "With no adverts, only a few first users spread the word." : "The rest can only hear from someone they know."}
        error={errorFor("advertPercent")}
        wide
      >
        {(ids) => (
          <input
            {...ids}
            type="range"
            min={0}
            max={95}
            step={5}
            value={settings.advertPercent}
            style={{ backgroundSize: `${(settings.advertPercent / 95) * 100}% 100%` }}
            onChange={(event) => change({ advertPercent: Number(event.target.value) })}
          />
        )}
      </Field>
      <div className="choicePair">
        <Choice legend="Spread the adverts" value={settings.advertTiming} options={TIMING} onChange={(advertTiming) => change({ advertTiming })} />
        <Choice legend="How much people talk" value={settings.wordOfMouth} options={TALK} onChange={(wordOfMouth) => change({ wordOfMouth })} />
      </div>
    </section>
  );
}
