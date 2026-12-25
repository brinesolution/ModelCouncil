"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { StageList } from "@/components/stage-list";
import { cancelFullLiveSimulation, getFullLiveResult, getFullLiveStatus } from "@/lib/api";
import { ADDED_COST } from "@/lib/model-choice";
import { runStages } from "@/lib/run-settings";
import { keepRun } from "@/lib/run-store";
import type { FullLiveStatusResponse } from "@/types/full-live";

const POLL_MS = 1500;
const WORKING = ["queued", "simulating", "rendering", "cancelling"];

function heading(job: FullLiveStatusResponse): string {
  if (job.status === "cancelled") return "Stopped";
  if (job.status === "failed") return "This run failed";
  if (job.status === "cancelling") return "Stopping…";
  return `Writing out every conversation about ${job.product_name}`;
}

export function FullLiveProgress({ jobId }: { jobId: string }) {
  const router = useRouter();
  const [job, setJob] = useState<FullLiveStatusResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [stopping, setStopping] = useState(false);

  useEffect(() => {
    let left = false;
    let timer: ReturnType<typeof setTimeout> | undefined;

    async function poll() {
      try {
        const next = await getFullLiveStatus(jobId);
        if (left) return;
        setJob(next);
        setError(null);
        if (next.status === "completed") {
          const result = await getFullLiveResult(jobId);
          if (left) return;
          const page = await keepRun(result);
          window.scrollTo({ top: 0, behavior: "instant" });
          router.replace(page);
          return;
        }
        if (next.status === "cancelled" || next.status === "failed") return;
        timer = setTimeout(poll, POLL_MS);
      } catch (caught) {
        if (!left) setError(caught instanceof Error ? caught.message : "This run could not be found.");
      }
    }

    void poll();
    return () => {
      left = true;
      if (timer) clearTimeout(timer);
    };
  }, [jobId, router]);

  async function stop() {
    setStopping(true);
    try {
      setJob(await cancelFullLiveSimulation(jobId));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "The run could not be stopped.");
    } finally {
      setStopping(false);
    }
  }

  if (error || !job) {
    return (
      <div className="page">
        <section className="panel emptyState" aria-busy={!error}>
          <h1>{error ? "This run cannot be reached" : "Looking for the run…"}</h1>
          {error ? (
            <>
              <p>{error} Runs like this are lost when the server restarts.</p>
              <Link className="button" href="/simulate">New simulation</Link>
            </>
          ) : null}
        </section>
      </div>
    );
  }

  const working = WORKING.includes(job.status);
  const local = job.llm_provider === "ollama";
  const writing = job.status === "rendering" || (job.status === "cancelling" && job.processed_conversations > 0);
  const stages = runStages(true, true).filter((stage) => stage.key !== "writing");
  const facts: [string, string][] = [
    ["Model", local ? `${job.llm_model} on this computer` : job.llm_model],
    ["People", job.population_size.toLocaleString("en-US")],
    ["Conversations", job.total_conversations === null ? `Up to ${job.estimated_upper_bound_conversations.toLocaleString("en-US")}` : job.total_conversations.toLocaleString("en-US")],
  ];
  if (job.average_latency_ms > 0) facts.push(["Time for each", `${(job.average_latency_ms / 1000).toFixed(1)} s`]);
  if (job.total_tokens > 0) facts.push(["Cost so far", local ? "Free" : ADDED_COST[job.llm_provider] ?? `About $${job.estimated_cost_usd.toFixed(3)}`]);
  if (job.fallback_count > 0) facts.push(["Kept as a template", `${job.fallback_count.toLocaleString("en-US")}, because the reply could not be used`]);

  return (
    <div className="page">
      <section className="panel liveJob" aria-labelledby="live-title">
        <h1 id="live-title">{heading(job)}</h1>
        {job.status === "failed" ? <p className="notice noticeBad" role="alert">{job.error_message ?? "The server could not finish it."}</p> : null}
        {job.status === "cancelled" ? <p>There is no results page for a stopped run.</p> : null}
        {working ? (
          <div role="status">
            <StageList
              stages={[...stages, { key: "writing", label: "Writing out conversations" }]}
              current={writing ? "writing" : job.stage ?? "people"}
              done={writing ? job.processed_conversations : job.stage_done}
              total={writing ? job.total_conversations ?? 1 : job.stage_total}
            />
          </div>
        ) : null}
        <dl className="detailList">{facts.map(([name, value]) => <div key={name}><dt>{name}</dt><dd>{value}</dd></div>)}</dl>
        {working ? (
          <>
            <p className="hint">You can leave this page and come back to its address. The results open here when it is done.</p>
            <button type="button" className="button buttonPlain" onClick={stop} disabled={stopping || job.status === "cancelling"}>
              {stopping || job.status === "cancelling" ? "Stopping…" : "Stop"}
            </button>
          </>
        ) : (
          <Link className="button" href="/simulate">New simulation</Link>
        )}
      </section>
    </div>
  );
}
