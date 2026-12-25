"use client";

import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState, type FormEvent } from "react";

import { FullLiveDialog } from "@/features/setup/full-live-dialog";
import { LaunchSection } from "@/features/setup/launch-section";
import { ModelPicker } from "@/features/setup/model-picker";
import { PeopleSection } from "@/features/setup/people-section";
import { ProductSection } from "@/features/setup/product-section";
import { RunPanel } from "@/features/setup/run-panel";
import { TestsSection } from "@/features/setup/tests-section";
import { TuningSection } from "@/features/setup/tuning-section";
import { useModels } from "@/features/setup/use-models";
import { usePeople } from "@/features/setup/use-people";
import { useRun } from "@/features/setup/use-run";
import { startFullLiveSimulation, warmLocalModel } from "@/lib/api";
import { randomSeed } from "@/lib/launch-format";
import {
  MEASURED_RUNS_KEY,
  MODEL_CHOICE_KEY,
  measuredFor,
  outOfCredit,
  providerFor,
  readChoice,
  readMeasured,
  settleChoice,
  type ModelChoice,
} from "@/lib/model-choice";
import { DRAFT_KEY, buildRequest, findProblem, peopleIn, peopleRequest, readDraft, type RunSettings } from "@/lib/run-settings";
import { conversationUpperBound, effectiveSimulationConfig } from "@/lib/simulation-config";
import { useHydrated } from "@/lib/use-hydrated";

function read(key: string): string | null {
  try {
    return window.localStorage.getItem(key);
  } catch {
    return null;
  }
}

function write(key: string, value: unknown) {
  try {
    window.localStorage.setItem(key, JSON.stringify(value));
  } catch {
    // The page works without it. The choice is only not remembered.
  }
}

export function SetupForm() {
  // Saved settings only exist in the browser, so the form is drawn there.
  return useHydrated() ? <Form /> : <div className="setupLayout" aria-busy="true" />;
}

function Form() {
  const router = useRouter();
  const [settings, setSettings] = useState<RunSettings>(() => readDraft(read(DRAFT_KEY)));
  const [remembered, setRemembered] = useState<ModelChoice | null>(() => readChoice(read(MODEL_CHOICE_KEY)));
  const [measuredRuns] = useState(() => readMeasured(read(MEASURED_RUNS_KEY)));
  const [freshSeed] = useState(() => randomSeed());
  const [asking, setAsking] = useState(false);
  const { catalog, error: modelError, checking, refresh } = useModels();
  const run = useRun();

  const choice = useMemo<ModelChoice>(
    () => (catalog ? settleChoice(catalog, remembered) : remembered ?? { source: "deepseek", modelId: null }),
    [catalog, remembered],
  );
  const problem = findProblem(settings);
  const seed = settings.seed.trim() ? Number(settings.seed) : freshSeed;
  const peopleValid = !problem || !["ageMin", "ageMax", "seed", "advanced", "rounds"].includes(problem.field);
  const { people, problem: peopleProblem } = usePeople(peopleValid ? peopleRequest(settings, seed) : null);
  const peopleCount = peopleIn(settings);
  const provider = catalog ? providerFor(catalog, choice.source) : undefined;

  useEffect(() => {
    const timer = setTimeout(() => write(DRAFT_KEY, settings), 300);
    return () => clearTimeout(timer);
  }, [settings]);

  // A local model takes a while to load, so it is loaded while the form is being filled in.
  const localModel = choice.source === "ollama" ? choice.modelId : null;
  useEffect(() => {
    if (localModel) warmLocalModel(localModel).catch(() => { /* The run itself reports a real problem. */ });
  }, [localModel]);

  function change(next: Partial<RunSettings>) {
    run.clear();
    setSettings((current) => ({ ...current, ...next }));
  }

  function chooseModel(next: ModelChoice) {
    run.clear();
    setRemembered(next);
    write(MODEL_CHOICE_KEY, next);
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (problem || run.state.phase !== "idle") return;
    if (choice.source !== "rules" && settings.dialogue === "full_live") {
      setAsking(true);
      return;
    }
    void run.start(buildRequest(settings, choice, seed, null));
  }

  async function startFullLive() {
    setAsking(false);
    try {
      const job = await startFullLiveSimulation({
        ...buildRequest(settings, choice, seed, null),
        dialogue_mode: "full_live",
        full_live_confirmed: true,
        llm_provider: choice.source,
        llm_model: choice.modelId ?? "",
      });
      window.scrollTo({ top: 0, behavior: "instant" });
      router.push(`/simulations/full-live/${job.job_id}`);
    } catch (caught) {
      run.fail(caught instanceof Error ? caught.message : "The run could not start.");
    }
  }

  const errorFor = (field: keyof RunSettings) => (problem?.field === field ? problem.message : null);
  const section = { settings, change, errorFor };
  const calls = conversationUpperBound(
    effectiveSimulationConfig({
      advancedEnabled: settings.fineTuning,
      populationMode: settings.population,
      advancedValues: settings.advanced,
    }),
    settings.rounds,
  );

  return (
    <form className="setupLayout" onSubmit={submit} noValidate>
      <fieldset className="setupSections" disabled={run.state.phase !== "idle"}>
        <legend className="srOnly">Settings for this run</legend>
        <ModelPicker catalog={catalog} checking={checking} error={modelError} choice={choice} onChange={chooseModel} onRefresh={refresh} />
        {outOfCredit(provider) ? (
          <p className="notice noticeWarn">DeepSeek has no credit left, so a run would fail. Top it up, or use Ollama meanwhile.</p>
        ) : null}
        <ProductSection {...section} />
        <PeopleSection {...section} />
        <LaunchSection {...section} />
        <TestsSection {...section} source={choice.source} />
        <TuningSection {...section} />
      </fieldset>
      <RunPanel
        settings={settings}
        choice={choice}
        people={people}
        peopleCount={peopleCount}
        peopleProblem={peopleProblem}
        problem={problem}
        state={run.state}
        measured={measuredFor(measuredRuns, choice, peopleCount)}
        onStop={run.stop}
      />
      {asking ? <FullLiveDialog calls={calls} choice={choice} onCancel={() => setAsking(false)} onConfirm={startFullLive} /> : null}
    </form>
  );
}
