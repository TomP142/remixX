"use client";

import { useState, useEffect, useCallback } from "react";
import { api } from "@/lib/api";
import { usePipelineStore } from "@/stores/pipelineStore";
import type { Evaluation } from "@/types";

interface IterationLogProps {
  projectId: string;
}

function scoreColorClass(score: number): string {
  if (score >= 8) return "text-green-400 bg-green-400/10 border-green-500/30";
  if (score >= 6) return "text-yellow-400 bg-yellow-400/10 border-yellow-500/30";
  return "text-red-400 bg-red-400/10 border-red-500/30";
}

function ScoreChip({ label, value }: { label: string; value: number }) {
  const colorClass = scoreColorClass(value);
  return (
    <div
      className={[
        "inline-flex items-center gap-1 rounded border px-2 py-0.5 text-xs font-medium",
        colorClass,
      ].join(" ")}
      title={label}
    >
      <span className="max-w-[80px] truncate text-zinc-400">{label}</span>
      <span>{value.toFixed(1)}</span>
    </div>
  );
}

function EvaluationCard({ evaluation }: { evaluation: Evaluation }) {
  const objectiveEntries = evaluation.objective_scores
    ? Object.entries(evaluation.objective_scores)
    : [];
  const subjectiveEntries = evaluation.subjective_scores
    ? Object.entries(evaluation.subjective_scores)
    : [];

  return (
    <div className="flex flex-col gap-3 rounded-xl border border-zinc-800 bg-zinc-900/60 p-4">
      {/* Header row */}
      <div className="flex items-center gap-3">
        <div className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-violet-900/60 text-xs font-bold text-violet-300">
          {evaluation.iteration}
        </div>
        <span className="text-sm font-medium text-zinc-300">
          Iteration {evaluation.iteration}
        </span>
        <div className="ml-auto">
          {evaluation.passed ? (
            <span className="inline-flex items-center gap-1 rounded-full border border-green-600/40 bg-green-900/30 px-2.5 py-0.5 text-xs font-semibold text-green-300">
              <svg
                xmlns="http://www.w3.org/2000/svg"
                viewBox="0 0 16 16"
                fill="currentColor"
                className="h-3 w-3"
                aria-hidden="true"
              >
                <path
                  fillRule="evenodd"
                  d="M12.416 3.376a.75.75 0 0 1 .208 1.04l-5 7.5a.75.75 0 0 1-1.154.114l-3-3a.75.75 0 0 1 1.06-1.06l2.353 2.353 4.493-6.74a.75.75 0 0 1 1.04-.207Z"
                  clipRule="evenodd"
                />
              </svg>
              Pass
            </span>
          ) : (
            <span className="inline-flex items-center gap-1 rounded-full border border-red-600/40 bg-red-900/30 px-2.5 py-0.5 text-xs font-semibold text-red-300">
              <svg
                xmlns="http://www.w3.org/2000/svg"
                viewBox="0 0 16 16"
                fill="currentColor"
                className="h-3 w-3"
                aria-hidden="true"
              >
                <path d="M5.28 4.22a.75.75 0 0 0-1.06 1.06L6.94 8l-2.72 2.72a.75.75 0 1 0 1.06 1.06L8 9.06l2.72 2.72a.75.75 0 1 0 1.06-1.06L9.06 8l2.72-2.72a.75.75 0 0 0-1.06-1.06L8 6.94 5.28 4.22Z" />
              </svg>
              Fail
            </span>
          )}
        </div>
      </div>

      {/* Objective scores */}
      {objectiveEntries.length > 0 && (
        <div className="flex flex-col gap-1.5">
          <p className="text-xs font-medium uppercase tracking-wider text-zinc-600">
            Objective
          </p>
          <div className="flex flex-wrap gap-1.5">
            {objectiveEntries.map(([key, value]) => (
              <ScoreChip key={key} label={key.replace(/_/g, " ")} value={value} />
            ))}
          </div>
        </div>
      )}

      {/* Subjective scores */}
      {subjectiveEntries.length > 0 && (
        <div className="flex flex-col gap-1.5">
          <p className="text-xs font-medium uppercase tracking-wider text-zinc-600">
            Subjective
          </p>
          <div className="flex flex-wrap gap-1.5">
            {subjectiveEntries.map(([key, value]) => (
              <ScoreChip key={key} label={key.replace(/_/g, " ")} value={value} />
            ))}
          </div>
        </div>
      )}

      {/* Feedback */}
      {evaluation.feedback && (
        <div className="rounded-lg border border-zinc-800 bg-zinc-950/60 px-3 py-2">
          <p className="text-xs leading-relaxed text-zinc-400">{evaluation.feedback}</p>
        </div>
      )}
    </div>
  );
}

export default function IterationLog({ projectId }: IterationLogProps) {
  const [evaluations, setEvaluations] = useState<Evaluation[]>([]);
  const [loading, setLoading] = useState(false);
  const [isCollapsed, setIsCollapsed] = useState(false);

  const pipelineStage = usePipelineStore((s) => s.stage);

  const fetchEvaluations = useCallback(async () => {
    setLoading(true);
    try {
      const data = await api.fetchEvaluations(projectId);
      setEvaluations(data);
    } catch {
      // Evaluations may not exist yet; fail silently
    } finally {
      setLoading(false);
    }
  }, [projectId]);

  // Initial fetch
  useEffect(() => {
    void fetchEvaluations();
  }, [fetchEvaluations]);

  // Re-fetch when pipeline signals a new evaluation or completion
  useEffect(() => {
    if (pipelineStage === "evaluating" || pipelineStage === "iterating" || pipelineStage === "complete") {
      void fetchEvaluations();
    }
  }, [pipelineStage, fetchEvaluations]);

  if (evaluations.length === 0 && !loading) return null;

  return (
    <div className="border-t border-zinc-800">
      {/* Header */}
      <button
        type="button"
        onClick={() => setIsCollapsed((c) => !c)}
        className="flex w-full items-center gap-2 px-4 py-2.5 text-left transition-colors hover:bg-zinc-800/30"
        aria-expanded={!isCollapsed}
        aria-controls="iteration-log-body"
      >
        <svg
          xmlns="http://www.w3.org/2000/svg"
          viewBox="0 0 20 20"
          fill="currentColor"
          className="h-4 w-4 shrink-0 text-violet-400"
          aria-hidden="true"
        >
          <path
            fillRule="evenodd"
            d="M10 18a8 8 0 1 0 0-16 8 8 0 0 0 0 16Zm.75-13a.75.75 0 0 0-1.5 0v5c0 .414.336.75.75.75h4a.75.75 0 0 0 0-1.5h-3.25V5Z"
            clipRule="evenodd"
          />
        </svg>
        <span className="text-sm font-medium text-zinc-200">Iteration Log</span>
        {loading && (
          <span className="h-3 w-3 animate-spin rounded-full border-2 border-zinc-700 border-t-violet-500" />
        )}
        {evaluations.length > 0 && (
          <span className="rounded-full bg-zinc-800 px-2 py-0.5 text-xs font-medium text-zinc-400">
            {evaluations.length}
          </span>
        )}
        <svg
          xmlns="http://www.w3.org/2000/svg"
          viewBox="0 0 20 20"
          fill="currentColor"
          className={[
            "ml-auto h-4 w-4 shrink-0 text-zinc-500 transition-transform duration-200",
            isCollapsed ? "-rotate-90" : "",
          ].join(" ")}
          aria-hidden="true"
        >
          <path
            fillRule="evenodd"
            d="M5.22 8.22a.75.75 0 0 1 1.06 0L10 11.94l3.72-3.72a.75.75 0 1 1 1.06 1.06l-4.25 4.25a.75.75 0 0 1-1.06 0L5.22 9.28a.75.75 0 0 1 0-1.06Z"
            clipRule="evenodd"
          />
        </svg>
      </button>

      {/* Body */}
      {!isCollapsed && (
        <div
          id="iteration-log-body"
          className="flex flex-col gap-3 px-4 pb-4"
        >
          {loading && evaluations.length === 0 ? (
            <div className="flex items-center justify-center py-6">
              <span className="h-5 w-5 animate-spin rounded-full border-2 border-zinc-700 border-t-violet-500" />
            </div>
          ) : (
            evaluations
              .slice()
              .sort((a, b) => a.iteration - b.iteration)
              .map((evaluation) => (
                <EvaluationCard key={evaluation.id} evaluation={evaluation} />
              ))
          )}
        </div>
      )}
    </div>
  );
}
