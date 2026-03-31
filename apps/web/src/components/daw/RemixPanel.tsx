"use client";

import { useState, useCallback } from "react";
import { api } from "@/lib/api";
import { usePipelineStore } from "@/stores/pipelineStore";

interface RemixPanelProps {
  projectId: string;
  onRemixStarted: () => void;
}

const GENRE_PRESETS = [
  "Drum & Bass",
  "Lo-Fi",
  "Trap",
  "House",
  "Ambient",
] as const;

export default function RemixPanel({ projectId, onRemixStarted }: RemixPanelProps) {
  const [prompt, setPrompt] = useState("");
  const [selectedGenre, setSelectedGenre] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [isCollapsed, setIsCollapsed] = useState(false);

  const pipelineStage = usePipelineStore((s) => s.stage);
  const isRemixInProgress =
    pipelineStage === "planning" ||
    pipelineStage === "remixing" ||
    pipelineStage === "evaluating" ||
    pipelineStage === "iterating";

  const handleGenreClick = useCallback((genre: string) => {
    if (selectedGenre === genre) {
      setSelectedGenre(null);
      setPrompt("");
    } else {
      setSelectedGenre(genre);
      setPrompt(`Remix into ${genre}`);
    }
  }, [selectedGenre]);

  const handlePromptChange = useCallback((e: React.ChangeEvent<HTMLTextAreaElement>) => {
    setPrompt(e.target.value);
    setSelectedGenre(null);
  }, []);

  const handleStartRemix = useCallback(async () => {
    setIsSubmitting(true);
    setSubmitError(null);
    try {
      await api.startRemix(projectId, prompt.trim() || undefined);
      onRemixStarted();
    } catch (err) {
      setSubmitError(err instanceof Error ? err.message : "Failed to start remix");
    } finally {
      setIsSubmitting(false);
    }
  }, [projectId, prompt, onRemixStarted]);

  const isDisabled = isRemixInProgress || isSubmitting;

  return (
    <div className="border-b border-zinc-800 bg-zinc-950/40">
      {/* Panel header */}
      <button
        type="button"
        onClick={() => setIsCollapsed((c) => !c)}
        className="flex w-full items-center gap-2 px-4 py-2.5 text-left transition-colors hover:bg-zinc-800/30"
        aria-expanded={!isCollapsed}
        aria-controls="remix-panel-body"
      >
        <svg
          xmlns="http://www.w3.org/2000/svg"
          viewBox="0 0 20 20"
          fill="currentColor"
          className="h-4 w-4 shrink-0 text-violet-400"
          aria-hidden="true"
        >
          <path d="M15.98 1.804a1 1 0 0 0-1.96 0l-.24 1.192a1 1 0 0 1-.784.785l-1.192.238a1 1 0 0 0 0 1.962l1.192.238a1 1 0 0 1 .785.785l.238 1.192a1 1 0 0 0 1.962 0l.238-1.192a1 1 0 0 1 .785-.785l1.192-.238a1 1 0 0 0 0-1.962l-1.192-.238a1 1 0 0 1-.785-.785l-.238-1.192ZM6.949 5.684a1 1 0 0 0-1.898 0l-.683 2.051a1 1 0 0 1-.633.633l-2.051.683a1 1 0 0 0 0 1.898l2.051.684a1 1 0 0 1 .633.632l.683 2.051a1 1 0 0 0 1.898 0l.683-2.051a1 1 0 0 1 .633-.633l2.051-.683a1 1 0 0 0 0-1.898l-2.051-.683a1 1 0 0 1-.633-.633L6.949 5.684Z" />
        </svg>
        <span className="text-sm font-medium text-zinc-200">AI Remix</span>
        {isRemixInProgress && (
          <span className="ml-1 inline-flex items-center gap-1.5 rounded-full bg-violet-900/50 px-2 py-0.5 text-xs text-violet-300">
            <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-violet-400" />
            In progress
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

      {/* Panel body */}
      {!isCollapsed && (
        <div id="remix-panel-body" className="flex flex-col gap-3 px-4 pb-4">
          {/* Genre quick-select */}
          <div className="flex flex-wrap gap-2">
            {GENRE_PRESETS.map((genre) => (
              <button
                key={genre}
                type="button"
                disabled={isDisabled}
                onClick={() => handleGenreClick(genre)}
                aria-pressed={selectedGenre === genre}
                className={[
                  "rounded-full border px-3 py-1 text-xs font-medium transition-colors",
                  isDisabled
                    ? "cursor-not-allowed opacity-40"
                    : selectedGenre === genre
                    ? "border-violet-500 bg-violet-600 text-white"
                    : "border-violet-800 bg-transparent text-violet-300 hover:border-violet-600 hover:bg-violet-900/30",
                ].join(" ")}
              >
                {genre}
              </button>
            ))}
          </div>

          {/* Prompt input */}
          <textarea
            value={prompt}
            onChange={handlePromptChange}
            disabled={isDisabled}
            placeholder='Describe your remix (e.g., "Add heavy reverb to the drums and slow the BPM to 90")'
            rows={2}
            className={[
              "w-full resize-none rounded-lg border bg-zinc-900 px-3 py-2 text-sm text-zinc-100 placeholder-zinc-600 outline-none transition-colors",
              isDisabled
                ? "cursor-not-allowed opacity-50 border-zinc-800"
                : "border-zinc-700 focus:border-violet-600 focus:ring-1 focus:ring-violet-600/30",
            ].join(" ")}
          />

          {/* Error message */}
          {submitError && (
            <p className="text-xs text-red-400" role="alert">
              {submitError}
            </p>
          )}

          {/* Start button */}
          <div className="flex items-center justify-end">
            <button
              type="button"
              disabled={isDisabled}
              onClick={() => void handleStartRemix()}
              className={[
                "inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-semibold transition-all",
                isDisabled
                  ? "cursor-not-allowed bg-violet-900/30 text-violet-500 opacity-60"
                  : "bg-violet-600 text-white shadow-sm hover:bg-violet-500 active:scale-95",
              ].join(" ")}
            >
              {isSubmitting ? (
                <>
                  <span className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-white/30 border-t-white" />
                  Starting...
                </>
              ) : isRemixInProgress ? (
                <>
                  <span className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-violet-400/30 border-t-violet-400" />
                  Remixing...
                </>
              ) : (
                "Start Remix"
              )}
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
