"use client";

import { usePipelineStore } from "@/stores/pipelineStore";
import type { PipelineStage } from "@/types";

const STAGE_LABELS: Record<PipelineStage, string> = {
  idle: "Waiting",
  uploading: "Uploading",
  analyzing: "Analyzing audio",
  separating: "Separating stems",
  generating_waveforms: "Generating waveforms",
  planning: "Planning remix",
  remixing: "Applying effects & generating",
  evaluating: "Evaluating quality",
  iterating: "Iterating (improving)",
  complete: "Complete",
  failed: "Failed",
};

const STAGE_ORDER: PipelineStage[] = [
  "uploading",
  "analyzing",
  "separating",
  "generating_waveforms",
  "planning",
  "remixing",
  "evaluating",
  "iterating",
  "complete",
];

export default function PipelineProgress() {
  const stage = usePipelineStore((s) => s.stage);
  const progress = usePipelineStore((s) => s.progress);
  const message = usePipelineStore((s) => s.message);
  const connected = usePipelineStore((s) => s.connected);

  const isFailed = stage === "failed";
  const isComplete = stage === "complete";

  return (
    <div className="flex flex-col gap-6 rounded-2xl border border-zinc-800 bg-zinc-900/60 px-8 py-10">
      {/* Header */}
      <div className="flex items-center gap-3">
        {!isComplete && !isFailed && (
          <div
            className="h-5 w-5 shrink-0 animate-spin rounded-full border-2 border-zinc-700 border-t-violet-500"
            aria-hidden="true"
          />
        )}
        {isComplete && (
          <div className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-green-500/20 text-green-400">
            <svg
              xmlns="http://www.w3.org/2000/svg"
              viewBox="0 0 20 20"
              fill="currentColor"
              className="h-3 w-3"
              aria-hidden="true"
            >
              <path
                fillRule="evenodd"
                d="M16.704 4.153a.75.75 0 0 1 .143 1.052l-8 10.5a.75.75 0 0 1-1.127.075l-4.5-4.5a.75.75 0 0 1 1.06-1.06l3.894 3.893 7.48-9.817a.75.75 0 0 1 1.05-.143Z"
                clipRule="evenodd"
              />
            </svg>
          </div>
        )}
        {isFailed && (
          <div className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-red-500/20 text-red-400">
            <svg
              xmlns="http://www.w3.org/2000/svg"
              viewBox="0 0 20 20"
              fill="currentColor"
              className="h-3 w-3"
              aria-hidden="true"
            >
              <path d="M6.28 5.22a.75.75 0 0 0-1.06 1.06L8.94 10l-3.72 3.72a.75.75 0 1 0 1.06 1.06L10 11.06l3.72 3.72a.75.75 0 1 0 1.06-1.06L11.06 10l3.72-3.72a.75.75 0 0 0-1.06-1.06L10 8.94 6.28 5.22Z" />
            </svg>
          </div>
        )}

        <div className="flex flex-col gap-0.5">
          <p className={[
            "font-semibold text-sm",
            isFailed ? "text-red-300" : isComplete ? "text-green-300" : "text-zinc-100",
          ].join(" ")}>
            {STAGE_LABELS[stage]}
          </p>
          {message && (
            <p className="text-xs text-zinc-400">{message}</p>
          )}
        </div>

        {!connected && !isComplete && !isFailed && (
          <span className="ml-auto text-xs text-zinc-600">Connecting...</span>
        )}
      </div>

      {/* Progress bar */}
      {!isFailed && (
        <div
          role="progressbar"
          aria-valuenow={progress}
          aria-valuemin={0}
          aria-valuemax={100}
          aria-label={`${STAGE_LABELS[stage]}: ${progress}%`}
          className="h-1.5 w-full overflow-hidden rounded-full bg-zinc-800"
        >
          <div
            className={[
              "h-full rounded-full transition-all duration-500 ease-out",
              isComplete ? "bg-green-500" : "bg-violet-500",
            ].join(" ")}
            style={{ width: `${isComplete ? 100 : progress}%` }}
          />
        </div>
      )}

      {/* Stage indicators */}
      <div className="flex items-center gap-1.5">
        {STAGE_ORDER.filter((s) => s !== "complete").map((s, index) => {
          const stageIndex = STAGE_ORDER.indexOf(stage);
          const thisIndex = STAGE_ORDER.indexOf(s);
          const isDone = stageIndex > thisIndex || isComplete;
          const isCurrent = stageIndex === thisIndex && !isComplete;

          return (
            <div key={s} className="flex items-center gap-1.5">
              <div
                className={[
                  "h-1.5 rounded-full transition-colors duration-300",
                  isCurrent
                    ? "w-6 bg-violet-500 animate-pulse"
                    : isDone
                    ? "w-4 bg-violet-700"
                    : "w-4 bg-zinc-700",
                ].join(" ")}
                title={STAGE_LABELS[s]}
              />
              {index < STAGE_ORDER.filter((s) => s !== "complete").length - 1 && (
                <div className={["h-px w-2 transition-colors duration-300", isDone ? "bg-zinc-600" : "bg-zinc-800"].join(" ")} />
              )}
            </div>
          );
        })}
        <span className="ml-auto text-xs tabular-nums text-zinc-500">
          {isComplete ? "100" : progress}%
        </span>
      </div>
    </div>
  );
}
