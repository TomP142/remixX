"use client";

import { useCallback } from "react";
import { useTransportStore } from "@/stores/transportStore";
import { audioEngine } from "@/audio/AudioEngine";
import type { Project } from "@/types";

interface TransportControlsProps {
  project: Project;
}

function formatTime(seconds: number): string {
  const m = Math.floor(seconds / 60);
  const s = Math.floor(seconds % 60);
  const ms = Math.floor((seconds % 1) * 100);
  return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}.${String(ms).padStart(2, "0")}`;
}

export default function TransportControls({ project }: TransportControlsProps) {
  const playing = useTransportStore((s) => s.playing);
  const currentTime = useTransportStore((s) => s.currentTime);
  const duration = useTransportStore((s) => s.duration);

  const handlePlayPause = useCallback(() => {
    if (playing) {
      audioEngine.pause();
    } else {
      void audioEngine.play();
    }
  }, [playing]);

  const handleStop = useCallback(() => {
    audioEngine.stop();
  }, []);

  const handleSeek = useCallback((e: React.ChangeEvent<HTMLInputElement>) => {
    audioEngine.seek(parseFloat(e.target.value));
  }, []);

  const progress = duration > 0 ? (currentTime / duration) * 100 : 0;

  return (
    <div className="flex flex-col gap-2 rounded-xl border border-zinc-800 bg-zinc-900 px-4 py-3">
      <div className="flex items-center gap-4">
        {/* Stop button */}
        <button
          type="button"
          onClick={handleStop}
          className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-zinc-700 bg-zinc-800 text-zinc-300 transition-colors hover:border-zinc-600 hover:bg-zinc-700 hover:text-zinc-100 active:scale-95"
          aria-label="Stop"
        >
          <svg
            xmlns="http://www.w3.org/2000/svg"
            viewBox="0 0 16 16"
            fill="currentColor"
            className="h-3 w-3"
            aria-hidden="true"
          >
            <rect x="2" y="2" width="12" height="12" rx="1" />
          </svg>
        </button>

        {/* Play/Pause button */}
        <button
          type="button"
          onClick={handlePlayPause}
          className={[
            "flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border transition-all active:scale-95",
            playing
              ? "border-violet-600 bg-violet-600 text-white hover:bg-violet-500"
              : "border-violet-700 bg-violet-900/50 text-violet-300 hover:bg-violet-800/60 hover:text-violet-100",
          ].join(" ")}
          aria-label={playing ? "Pause" : "Play"}
        >
          {playing ? (
            <svg
              xmlns="http://www.w3.org/2000/svg"
              viewBox="0 0 20 20"
              fill="currentColor"
              className="h-4 w-4"
              aria-hidden="true"
            >
              <path d="M5.75 3a.75.75 0 0 0-.75.75v12.5c0 .414.336.75.75.75h1.5a.75.75 0 0 0 .75-.75V3.75A.75.75 0 0 0 7.25 3h-1.5ZM12.75 3a.75.75 0 0 0-.75.75v12.5c0 .414.336.75.75.75h1.5a.75.75 0 0 0 .75-.75V3.75A.75.75 0 0 0 14.25 3h-1.5Z" />
            </svg>
          ) : (
            <svg
              xmlns="http://www.w3.org/2000/svg"
              viewBox="0 0 20 20"
              fill="currentColor"
              className="h-4 w-4 translate-x-0.5"
              aria-hidden="true"
            >
              <path d="M6.3 2.84A1.5 1.5 0 0 0 4 4.11v11.78a1.5 1.5 0 0 0 2.3 1.27l9.344-5.891a1.5 1.5 0 0 0 0-2.538L6.3 2.84Z" />
            </svg>
          )}
        </button>

        {/* Time display */}
        <div className="flex items-baseline gap-1 font-mono text-sm tabular-nums">
          <span className="text-zinc-100">{formatTime(currentTime)}</span>
          <span className="text-zinc-600">/</span>
          <span className="text-zinc-500">{formatTime(duration)}</span>
        </div>

        {/* Spacer */}
        <div className="flex-1" />

        {/* Project metadata chips */}
        <div className="flex items-center gap-2">
          {project.bpm && (
            <MetaChip label="BPM" value={project.bpm.toString()} />
          )}
          {project.key && (
            <MetaChip label="Key" value={project.key} />
          )}
          {project.time_signature && (
            <MetaChip label="Time" value={project.time_signature} />
          )}
        </div>
      </div>

      {/* Seek slider */}
      <div className="relative flex items-center">
        <input
          type="range"
          min={0}
          max={duration || 1}
          step={0.01}
          value={currentTime}
          onChange={handleSeek}
          className="w-full cursor-pointer appearance-none rounded-full [&::-webkit-slider-runnable-track]:h-1.5 [&::-webkit-slider-runnable-track]:rounded-full [&::-webkit-slider-thumb]:mt-[-3px] [&::-webkit-slider-thumb]:h-3.5 [&::-webkit-slider-thumb]:w-3.5 [&::-webkit-slider-thumb]:appearance-none [&::-webkit-slider-thumb]:rounded-full [&::-webkit-slider-thumb]:bg-violet-400 [&::-webkit-slider-thumb]:shadow-sm hover:[&::-webkit-slider-thumb]:bg-violet-300"
          aria-label="Seek position"
          style={{
            background: `linear-gradient(to right, rgb(139 92 246) ${progress}%, rgb(39 39 42) ${progress}%)`,
          }}
        />
      </div>
    </div>
  );
}

function MetaChip({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-center gap-1 rounded-md border border-zinc-800 bg-zinc-950 px-2 py-1 text-xs">
      <span className="text-zinc-600">{label}</span>
      <span className="font-medium text-zinc-300">{value}</span>
    </div>
  );
}
