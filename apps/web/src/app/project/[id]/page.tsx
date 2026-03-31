"use client";

import { useEffect, useRef } from "react";
import Link from "next/link";
import { use } from "react";
import { useProjectStore } from "@/stores/projectStore";
import { useWebSocket } from "@/hooks/useWebSocket";
import { usePipelineStore } from "@/stores/pipelineStore";
import DAWLayout from "@/components/daw/DAWLayout";
import PipelineProgress from "@/components/progress/PipelineProgress";
import type { ProjectStatus } from "@/types";

interface PageProps {
  params: Promise<{ id: string }>;
}

const STATUS_LABELS: Record<ProjectStatus, string> = {
  uploading: "Uploading",
  analyzing: "Analyzing",
  separating: "Separating stems",
  planning: "Planning remix",
  remixing: "Remixing",
  evaluating: "Evaluating",
  complete: "Complete",
  failed: "Failed",
};

const STATUS_COLORS: Record<ProjectStatus, string> = {
  uploading: "bg-blue-900/40 text-blue-300 border-blue-700",
  analyzing: "bg-yellow-900/40 text-yellow-300 border-yellow-700",
  separating: "bg-orange-900/40 text-orange-300 border-orange-700",
  planning: "bg-purple-900/40 text-purple-300 border-purple-700",
  remixing: "bg-violet-900/40 text-violet-300 border-violet-700",
  evaluating: "bg-indigo-900/40 text-indigo-300 border-indigo-700",
  complete: "bg-green-900/40 text-green-300 border-green-700",
  failed: "bg-red-900/40 text-red-300 border-red-700",
};

// Statuses where the pipeline is actively processing (show progress UI)
const PROCESSING_STATUSES: ProjectStatus[] = [
  "uploading",
  "analyzing",
  "separating",
  "planning",
  "remixing",
  "evaluating",
];

// Statuses where a remix is in flight (project went back to processing after completing)
const REMIX_PROCESSING_STATUSES: ProjectStatus[] = [
  "planning",
  "remixing",
  "evaluating",
];

const POLL_INTERVAL_MS = 3000;

export default function ProjectPage({ params }: PageProps) {
  const { id } = use(params);

  const fetchProject = useProjectStore((s) => s.fetchProject);
  const currentProject = useProjectStore((s) => s.currentProject);
  const loading = useProjectStore((s) => s.loading);
  const error = useProjectStore((s) => s.error);

  const pipelineStage = usePipelineStore((s) => s.stage);

  // Connect WebSocket for pipeline progress updates
  useWebSocket(id);

  // Initial fetch
  useEffect(() => {
    void fetchProject(id);
  }, [id, fetchProject]);

  // Poll every 3s while processing to catch status changes (including completion)
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const isProcessing = currentProject
    ? PROCESSING_STATUSES.includes(currentProject.status)
    : false;

  useEffect(() => {
    if (!isProcessing) {
      if (pollRef.current !== null) {
        clearInterval(pollRef.current);
        pollRef.current = null;
      }
      return;
    }

    pollRef.current = setInterval(() => {
      void fetchProject(id);
    }, POLL_INTERVAL_MS);

    return () => {
      if (pollRef.current !== null) {
        clearInterval(pollRef.current);
        pollRef.current = null;
      }
    };
  }, [isProcessing, id, fetchProject]);

  // When pipeline signals complete, re-fetch project to get the latest status
  useEffect(() => {
    if (pipelineStage === "complete") {
      void fetchProject(id);
    }
  }, [pipelineStage, id, fetchProject]);

  if (loading && !currentProject) {
    return (
      <main className="flex flex-1 flex-col items-center justify-center px-4 py-16">
        <div className="flex flex-col items-center gap-4 text-zinc-400">
          <div
            className="h-8 w-8 animate-spin rounded-full border-2 border-zinc-700 border-t-violet-500"
            aria-label="Loading"
          />
          <p className="text-sm">Loading project...</p>
        </div>
      </main>
    );
  }

  if (error && !currentProject) {
    return (
      <main className="flex flex-1 flex-col items-center justify-center px-4 py-16">
        <div className="flex flex-col items-center gap-4 text-center">
          <p className="text-red-400" role="alert">{error}</p>
          <Link
            href="/"
            className="text-sm text-violet-400 hover:text-violet-300 underline underline-offset-4"
          >
            Back to home
          </Link>
        </div>
      </main>
    );
  }

  if (!currentProject) return null;

  // A remix is in flight when the project has gone back to processing after being complete
  const isRemixInProgress = REMIX_PROCESSING_STATUSES.includes(currentProject.status);

  return (
    <main className="flex flex-1 flex-col px-4 py-10 max-w-5xl mx-auto w-full gap-8">
      {/* Header */}
      <div className="flex flex-col gap-4">
        <Link
          href="/"
          className="inline-flex items-center gap-1.5 text-sm text-zinc-500 hover:text-zinc-300 transition-colors w-fit"
        >
          <svg
            xmlns="http://www.w3.org/2000/svg"
            viewBox="0 0 20 20"
            fill="currentColor"
            className="h-4 w-4"
            aria-hidden="true"
          >
            <path
              fillRule="evenodd"
              d="M11.78 5.22a.75.75 0 0 1 0 1.06L8.06 10l3.72 3.72a.75.75 0 1 1-1.06 1.06l-4.25-4.25a.75.75 0 0 1 0-1.06l4.25-4.25a.75.75 0 0 1 1.06 0Z"
              clipRule="evenodd"
            />
          </svg>
          Back
        </Link>

        <div className="flex flex-col gap-2">
          <div className="flex items-center gap-3 flex-wrap">
            <h1 className="text-3xl font-bold text-zinc-100">{currentProject.name}</h1>
            <span
              className={[
                "inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold",
                STATUS_COLORS[currentProject.status],
              ].join(" ")}
            >
              {STATUS_LABELS[currentProject.status]}
            </span>
          </div>
          <p className="text-sm text-zinc-500">
            <span className="text-zinc-400">File:</span>{" "}
            {currentProject.original_filename}
          </p>
          {currentProject.prompt && (
            <p className="text-sm text-zinc-500">
              <span className="text-zinc-400">Prompt:</span> {currentProject.prompt}
            </p>
          )}
        </div>

        {/* Metadata row */}
        {(currentProject.bpm || currentProject.key || currentProject.time_signature) && (
          <div className="flex gap-4 flex-wrap">
            {currentProject.bpm && (
              <MetaChip label="BPM" value={currentProject.bpm.toString()} />
            )}
            {currentProject.key && (
              <MetaChip label="Key" value={currentProject.key} />
            )}
            {currentProject.time_signature && (
              <MetaChip label="Time" value={currentProject.time_signature} />
            )}
          </div>
        )}
      </div>

      {/* Main content area */}
      {currentProject.status === "complete" ? (
        // DAW view — RemixPanel is integrated inside DAWLayout
        <DAWLayout project={currentProject} />
      ) : currentProject.status === "failed" ? (
        <div className="flex flex-col items-center justify-center gap-4 rounded-2xl border border-red-900/50 bg-red-950/20 px-8 py-20 text-center">
          <p className="text-lg font-medium text-red-300">Processing failed</p>
          <p className="text-sm text-zinc-500">
            Something went wrong while processing your track. Please try again.
          </p>
        </div>
      ) : isRemixInProgress ? (
        // Remix triggered from a complete project — show progress overlay alongside DAW
        <div className="flex flex-col gap-4">
          <div className="rounded-2xl border border-violet-800/40 bg-violet-950/20 px-6 py-4">
            <PipelineProgress />
          </div>
        </div>
      ) : (
        // Initial processing (upload → stems → waveforms)
        <div className="flex flex-col gap-6 rounded-2xl border border-zinc-800 bg-zinc-900/50 px-8 py-10">
          <PipelineProgress />
        </div>
      )}
    </main>
  );
}

function MetaChip({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-center gap-1.5 rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-1.5 text-sm">
      <span className="text-zinc-500">{label}</span>
      <span className="font-medium text-zinc-200">{value}</span>
    </div>
  );
}
