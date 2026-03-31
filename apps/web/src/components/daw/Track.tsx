"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useMixerStore } from "@/stores/mixerStore";
import { useTransportStore } from "@/stores/transportStore";
import { audioEngine } from "@/audio/AudioEngine";
import { api } from "@/lib/api";
import WaveformDisplay from "./WaveformDisplay";
import type { Track as TrackType, WaveformData } from "@/types";

interface TrackProps {
  track: TrackType;
  projectId: string;
}

const TYPE_BADGE: Record<TrackType["type"], { label: string; className: string }> = {
  original: { label: "Original", className: "bg-zinc-800 text-zinc-400 border-zinc-700" },
  stem: { label: "Stem", className: "bg-violet-900/40 text-violet-300 border-violet-700" },
  generated: { label: "Generated", className: "bg-emerald-900/40 text-emerald-300 border-emerald-700" },
  processed: { label: "Processed", className: "bg-blue-900/40 text-blue-300 border-blue-700" },
};

const WAVEFORM_HEIGHT = 56;

export default function Track({ track, projectId }: TrackProps) {
  const mixerState = useMixerStore((s) => s.tracks[track.id]);
  const setVolume = useMixerStore((s) => s.setVolume);
  const setPan = useMixerStore((s) => s.setPan);
  const toggleMute = useMixerStore((s) => s.toggleMute);
  const toggleSolo = useMixerStore((s) => s.toggleSolo);

  const currentTime = useTransportStore((s) => s.currentTime);
  const duration = useTransportStore((s) => s.duration);

  const [waveformData, setWaveformData] = useState<WaveformData | null>(null);
  const waveformContainerRef = useRef<HTMLDivElement>(null);
  const [waveformWidth, setWaveformWidth] = useState(400);

  // Fetch waveform data
  useEffect(() => {
    if (!track.waveform_path) return;
    api
      .fetchWaveform(projectId, track.id)
      .then(setWaveformData)
      .catch((err: unknown) => {
        console.error(`Failed to load waveform for track ${track.id}:`, err);
      });
  }, [projectId, track.id, track.waveform_path]);

  // Measure waveform container width
  useEffect(() => {
    const el = waveformContainerRef.current;
    if (!el) return;
    const observer = new ResizeObserver((entries) => {
      const entry = entries[0];
      if (entry) setWaveformWidth(Math.floor(entry.contentRect.width));
    });
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  const handleVolumeChange = useCallback(
    (e: React.ChangeEvent<HTMLInputElement>) => {
      const db = parseFloat(e.target.value);
      setVolume(track.id, db);
      audioEngine.setVolume(track.id, db);
    },
    [track.id, setVolume],
  );

  const handlePanChange = useCallback(
    (e: React.ChangeEvent<HTMLInputElement>) => {
      const pan = parseInt(e.target.value, 10);
      setPan(track.id, pan);
      audioEngine.setPan(track.id, pan);
    },
    [track.id, setPan],
  );

  const handleMute = useCallback(() => {
    toggleMute(track.id);
    // After toggling, re-read the state (toggle happens sync in Zustand)
    const nextMuted = !mixerState?.mute;
    audioEngine.setMute(track.id, nextMuted);
  }, [track.id, toggleMute, mixerState?.mute]);

  const handleSolo = useCallback(() => {
    toggleSolo(track.id);
    const nextSoloed = !mixerState?.solo;
    audioEngine.setSolo(track.id, nextSoloed);
  }, [track.id, toggleSolo, mixerState?.solo]);

  if (!mixerState) return null;

  const badge = TYPE_BADGE[track.type];
  const isMuted = mixerState.mute;
  const isSoloed = mixerState.solo;
  const volumeDb = mixerState.volume_db;
  const pan = mixerState.pan;

  return (
    <div className="flex items-stretch gap-3 border-b border-zinc-800/60 bg-zinc-900 px-3 py-2 last:border-b-0 hover:bg-zinc-800/40 transition-colors">
      {/* Left: track info */}
      <div className="flex w-36 shrink-0 flex-col justify-center gap-1">
        <p className="truncate text-sm font-medium text-zinc-200" title={track.name}>
          {track.name}
        </p>
        <span
          className={[
            "inline-flex w-fit items-center rounded border px-1.5 py-0.5 text-xs font-medium",
            badge.className,
          ].join(" ")}
        >
          {badge.label}
        </span>
      </div>

      {/* Center: waveform */}
      <div
        ref={waveformContainerRef}
        className="flex flex-1 items-center overflow-hidden rounded-lg bg-zinc-950/60"
      >
        {waveformData ? (
          <WaveformDisplay
            peaks={waveformData.peaks}
            width={waveformWidth}
            height={WAVEFORM_HEIGHT}
            currentTime={currentTime}
            duration={duration > 0 ? duration : (track.duration ?? 0)}
          />
        ) : (
          <div className="flex h-14 w-full items-center justify-center">
            <div className="h-4 w-4 animate-spin rounded-full border-2 border-zinc-700 border-t-violet-500" />
          </div>
        )}
      </div>

      {/* Right: controls */}
      <div className="flex shrink-0 items-center gap-3">
        {/* Volume fader (vertical) */}
        <div className="flex flex-col items-center gap-1">
          <span className="text-[10px] tabular-nums text-zinc-500">
            {volumeDb >= 0 ? `+${volumeDb.toFixed(0)}` : volumeDb.toFixed(0)}
          </span>
          <input
            type="range"
            min={-60}
            max={6}
            step={0.5}
            value={volumeDb}
            onChange={handleVolumeChange}
            aria-label={`Volume for ${track.name}`}
            className="h-20 w-1.5 cursor-pointer appearance-none rounded-full bg-zinc-700 accent-violet-500 [writing-mode:vertical-lr] [direction:rtl]"
            style={{
              background: `linear-gradient(to top, rgb(139 92 246) ${((volumeDb + 60) / 66) * 100}%, rgb(63 63 70) ${((volumeDb + 60) / 66) * 100}%)`,
            }}
          />
        </div>

        {/* Pan knob */}
        <div className="flex flex-col items-center gap-1">
          <span className="text-[10px] tabular-nums text-zinc-500">
            {pan === 0 ? "C" : pan > 0 ? `R${pan}` : `L${Math.abs(pan)}`}
          </span>
          <input
            type="range"
            min={-100}
            max={100}
            step={1}
            value={pan}
            onChange={handlePanChange}
            aria-label={`Pan for ${track.name}`}
            className="w-16 cursor-pointer appearance-none rounded-full bg-zinc-700 accent-violet-500 [&::-webkit-slider-runnable-track]:h-1.5 [&::-webkit-slider-runnable-track]:rounded-full [&::-webkit-slider-thumb]:mt-[-3px] [&::-webkit-slider-thumb]:h-3 [&::-webkit-slider-thumb]:w-3 [&::-webkit-slider-thumb]:appearance-none [&::-webkit-slider-thumb]:rounded-full [&::-webkit-slider-thumb]:bg-zinc-300"
          />
        </div>

        {/* Mute and Solo buttons */}
        <div className="flex flex-col gap-1">
          <button
            type="button"
            onClick={handleMute}
            aria-label={`${isMuted ? "Unmute" : "Mute"} ${track.name}`}
            aria-pressed={isMuted}
            className={[
              "flex h-7 w-7 items-center justify-center rounded text-xs font-bold transition-colors",
              isMuted
                ? "bg-red-600 text-white hover:bg-red-500"
                : "border border-zinc-700 bg-zinc-800 text-zinc-400 hover:border-zinc-600 hover:text-zinc-200",
            ].join(" ")}
          >
            M
          </button>
          <button
            type="button"
            onClick={handleSolo}
            aria-label={`${isSoloed ? "Un-solo" : "Solo"} ${track.name}`}
            aria-pressed={isSoloed}
            className={[
              "flex h-7 w-7 items-center justify-center rounded text-xs font-bold transition-colors",
              isSoloed
                ? "bg-yellow-500 text-zinc-900 hover:bg-yellow-400"
                : "border border-zinc-700 bg-zinc-800 text-zinc-400 hover:border-zinc-600 hover:text-zinc-200",
            ].join(" ")}
          >
            S
          </button>
        </div>
      </div>
    </div>
  );
}
