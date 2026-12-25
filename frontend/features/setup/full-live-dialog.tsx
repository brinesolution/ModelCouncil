"use client";

import { useEffect, useRef, useState } from "react";

import type { ModelChoice } from "@/lib/model-choice";

const MANY_CALLS = 5_000;
const PHRASE = "FULL LIVE";

/** Asks before a run that writes out every conversation, because it can cost money or hours. */
export function FullLiveDialog({
  calls,
  choice,
  onCancel,
  onConfirm,
}: {
  calls: number;
  choice: ModelChoice;
  onCancel: () => void;
  onConfirm: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [typed, setTyped] = useState("");
  const many = calls > MANY_CALLS;
  const local = choice.source === "ollama";

  useEffect(() => {
    const element = dialog.current;
    element?.showModal();
    return () => element?.close();
  }, []);

  return (
    <dialog
      ref={dialog}
      className="dialog"
      aria-labelledby="full-live-title"
      onCancel={(event) => { event.preventDefault(); onCancel(); }}
      onClick={(event) => { if (event.target === dialog.current) onCancel(); }}
    >
      <div className="dialogBody">
        <h2 id="full-live-title">Write out every conversation?</h2>
        <p>
          {choice.modelId} will write up to <strong>{calls.toLocaleString("en-US")}</strong> conversations, one call each. The real number is usually lower.
        </p>
        <ul>
          <li>
            {local
              ? "It runs on this computer and costs nothing, but it can take hours and keeps the graphics card busy."
              : "DeepSeek charges for every call, and there is no limit on the total. Your pitch is sent to DeepSeek."}
          </li>
          <li>Only the wording changes. The numbers are the same as in a normal run.</li>
          <li>You can stop it at any time, but a stopped run has no results page.</li>
        </ul>
        {many ? (
          <label className="field fieldWide">
            <span>Type {PHRASE} to go ahead with this many calls</span>
            <input value={typed} onChange={(event) => setTyped(event.target.value)} autoComplete="off" spellCheck={false} />
          </label>
        ) : null}
        <div className="dialogActions">
          <button type="button" className="button buttonPlain" onClick={onCancel}>Cancel</button>
          <button type="button" className="button" disabled={many && typed !== PHRASE} onClick={onConfirm}>Start</button>
        </div>
      </div>
    </dialog>
  );
}
