"use client";

import { RunClock, StageList } from "@/components/stage-list";
import { CrowdPreview } from "@/features/population/crowd-preview";
import type { RunState } from "@/features/setup/use-run";
import { durationText, whoAnswered, type MeasuredRun, type ModelChoice } from "@/lib/model-choice";
import { runStages, type RunSettings, type SettingsProblem } from "@/lib/run-settings";
import type { PopulationPreview } from "@/types/results";

/** "About 1 in 5 Indian adults" reads better than a share with decimals. */
function shareText(share: number): string {
  if (share >= 0.995) return "Drawn from all Indian adults";
  if (share >= 0.1) return `Drawn from about ${Math.round(share * 100)}% of Indian adults`;
  return `Drawn from about ${(share * 100).toFixed(1)}% of Indian adults`;
}

export function RunPanel({
  settings,
  choice,
  people,
  peopleCount,
  peopleProblem,
  problem,
  state,
  measured,
  onStop,
}: {
  settings: RunSettings;
  choice: ModelChoice;
  people: PopulationPreview | null;
  peopleCount: number;
  peopleProblem: string | null;
  problem: SettingsProblem | null;
  state: RunState;
  measured: MeasuredRun | null;
  onStop: () => void;
}) {
  const byModel = choice.source !== "rules";
  const running = state.phase !== "idle";
  const progress = running ? state.progress : null;
  const who = whoAnswered(byModel ? "llm" : "rules", choice.source, choice.modelId);
  const blocked = problem?.message ?? peopleProblem;

  return (
    <aside className="runPanel" aria-label="This run">
      <CrowdPreview
        census={people}
        size={peopleCount}
        waiting={running && progress?.stage !== "simulating"}
      />
      <div className="runPanelBody">
        <p className="runPanelWho">
          <strong>{peopleCount.toLocaleString("en-US")} people</strong>
          <span>{people && !peopleProblem ? shareText(people.adult_share) : "One dot each"}</span>
        </p>

        {running ? (
          <div className="runningBox" role="status">
            <StageList
              stages={runStages(byModel, settings.priceTest && settings.price.trim() !== "")}
              current={progress?.stage ?? "people"}
              done={progress?.done ?? 0}
              total={progress?.total ?? 1}
            />
            <div className="runningFoot">
              <RunClock />
              <button type="button" className="button buttonPlain" onClick={onStop} disabled={state.phase === "stopping"}>
                {state.phase === "stopping" ? "Stopping…" : "Stop"}
              </button>
            </div>
          </div>
        ) : (
          <>
            {state.message ? (
              <p className={`notice ${state.stopped ? "" : "noticeBad"}`} role={state.stopped ? "status" : "alert"}>{state.message}</p>
            ) : null}
            {blocked ? <p className="notice noticeWarn">{blocked}</p> : null}
            <button type="submit" className="button buttonBig" disabled={Boolean(blocked)}>Run simulation</button>
            <p className="hint">
              {who} will answer.{" "}
              {measured ? `The last run like this took ${durationText(measured.seconds)}.` : ""}
            </p>
          </>
        )}
      </div>
    </aside>
  );
}
