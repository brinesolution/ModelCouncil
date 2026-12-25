"use client";

import { useId } from "react";

import { bestModel, modelNote, outOfCredit, providerFor, sizeText, usable, type ModelChoice } from "@/lib/model-choice";
import type { LlmProviderCatalog, LlmProviderDescriptor } from "@/types/llm-provider";
import type { ModelSource } from "@/types/simulation";

const CARDS: { source: ModelSource; name: string; where: string; text: string }[] = [
  { source: "deepseek", name: "DeepSeek", where: "Online", text: "Sharpest answers and the fastest. Costs about one US cent a run." },
  { source: "gemini", name: "Google Gemini", where: "Online", text: "Works with a free Google key, within daily limits. Google may read what you send on a free key." },
  { source: "custom", name: "Another service", where: "Online", text: "Use your own key for a service such as Groq, OpenRouter or OpenAI. Its prices and limits apply." },
  { source: "ollama", name: "Ollama", where: "On this computer", text: "Free, private and works offline. Slower, and less precise about who would buy." },
  { source: "rules", name: "No AI", where: "Fixed rules", text: "Instant, but it only matches keywords. Use it to try the page, not to judge a product." },
];

type State = { tone: "good" | "warn" | "off"; text: string };

function stateOf(source: ModelSource, provider: LlmProviderDescriptor | undefined, checking: boolean): State {
  if (source === "rules") return { tone: "good", text: "Always ready" };
  if (!provider) return { tone: "off", text: checking ? "Checking" : "Not found" };
  const { status_message: problem } = provider;
  if (!usable(provider)) return { tone: "off", text: problem };
  if (outOfCredit(provider)) return { tone: "warn", text: "Out of credit" };
  if (provider.credit_usd != null) {
    return { tone: provider.credit_usd < 0.05 ? "warn" : "good", text: `$${provider.credit_usd.toFixed(2)} credit left` };
  }
  if (source === "ollama") {
    return { tone: "good", text: `${provider.models.length} ${provider.models.length === 1 ? "model" : "models"} installed` };
  }
  return { tone: "good", text: "Ready" };
}

export function ModelPicker({
  catalog,
  checking,
  error,
  choice,
  onChange,
  onRefresh,
}: {
  catalog: LlmProviderCatalog | null;
  checking: boolean;
  error: string | null;
  choice: ModelChoice;
  onChange: (next: ModelChoice) => void;
  onRefresh: () => void;
}) {
  const name = useId();
  const chosen = catalog ? providerFor(catalog, choice.source) : undefined;

  return (
    <section className="setupSection" aria-labelledby="model-title">
      <div className="sectionTop">
        <div>
          <h2 id="model-title">Who answers for the people</h2>
          <p>The model reads your pitch and gives each person&apos;s first reaction.</p>
        </div>
        <button type="button" className="quietButton" onClick={onRefresh} disabled={checking}>
          {checking ? "Checking…" : "Check again"}
        </button>
      </div>

      {error ? <p className="notice noticeWarn" role="alert">{error}</p> : null}

      <div className="modelCards" role="radiogroup" aria-labelledby="model-title">
        {CARDS.map((card) => {
          const provider = catalog ? providerFor(catalog, card.source) : undefined;
          const state = stateOf(card.source, provider, checking);
          const blocked = card.source !== "rules" && !usable(provider);
          return (
            <label key={card.source} className="modelCard" data-blocked={blocked || undefined}>
              <input
                type="radio"
                name={name}
                checked={choice.source === card.source}
                disabled={blocked}
                onChange={() =>
                  onChange({ source: card.source, modelId: usable(provider) ? bestModel(provider)!.id : null })
                }
              />
              <span className="modelCardTop">
                <strong>{card.name}</strong>
                <small>{card.where}</small>
              </span>
              <span className="modelCardText">{card.text}</span>
              <span className={`modelState state-${state.tone}`}><i aria-hidden="true" />{state.text}</span>
            </label>
          );
        })}
      </div>

      {chosen && chosen.models.length > 1 ? (
        <fieldset className="modelList">
          <legend>{choice.source === "ollama" ? "Installed models" : "Model"}</legend>
          {chosen.models.map((model) => (
            <label key={model.id}>
              <input
                type="radio"
                name={`${name}-model`}
                checked={choice.modelId === model.id}
                onChange={() => onChange({ source: choice.source, modelId: model.id })}
              />
              <span>
                <strong>{model.label}</strong>
                <small>{[sizeText(model), modelNote(model.id)].filter(Boolean).join(". ")}</small>
              </span>
              {model.recommended ? <em>Recommended</em> : null}
            </label>
          ))}
        </fieldset>
      ) : null}
    </section>
  );
}
