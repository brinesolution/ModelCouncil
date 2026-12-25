"use client";

import { Choice, Field, Tick } from "@/components/fields";
import type { SettingsProps } from "@/features/setup/product-section";
import type { ModelSource } from "@/types/simulation";

/** How many people the server asks when the field is left empty. */
const AUTOMATIC: Partial<Record<ModelSource, number>> = { gemini: 160, custom: 160, ollama: 48 };

export function TestsSection({ settings, change, errorFor, source }: SettingsProps & { source: ModelSource }) {
  const byModel = source !== "rules";
  const automatic = AUTOMATIC[source] ?? 400;
  return (
    <section className="setupSection" aria-labelledby="tests-title">
      <div className="sectionTop">
        <div>
          <h2 id="tests-title">What to work out</h2>
          <p>Each of these adds a section to the results.</p>
        </div>
      </div>
      <Tick
        label="What if things went differently"
        hint="Replays the launch with fewer adverts, no word of mouth, other prices and more."
        checked={settings.whatIf}
        onChange={(whatIf) => change({ whatIf })}
      />
      <Tick
        label="Price test"
        hint={byModel ? "Asks some of the people again at four other prices." : "Needs an AI model."}
        checked={byModel && settings.priceTest}
        disabled={!byModel}
        onChange={(priceTest) => change({ priceTest })}
      />
      {byModel ? (
        <>
          <Choice
            legend="Conversations written out in full"
            value={settings.dialogue === "full_live" ? "full_live" : "balanced"}
            options={[
              { key: "balanced", label: "The main ones" },
              { key: "full_live", label: "Every single one" },
            ]}
            hint={settings.dialogue === "full_live"
              ? "Slow, and uses many calls. You confirm the number before it starts. The numbers stay the same."
              : "This changes the wording only, never the numbers."}
            onChange={(dialogue) => change({ dialogue })}
          />
          <Field
            label="People who answer one by one"
            hint={`Everybody else is matched to the most similar of them. Leave empty for ${automatic}. More is slower and slightly more exact.`}
            error={errorFor("respondents")}
          >
            {(ids) => (
              <input {...ids} name="respondents" inputMode="numeric" placeholder={`Automatic (${automatic})`} value={settings.respondents} onChange={(event) => change({ respondents: event.target.value })} />
            )}
          </Field>
        </>
      ) : null}
    </section>
  );
}
