"use client";

import { useEffect, useState, useCallback } from "react";
import { api } from "@/lib/api";
import { useMixerStore } from "@/stores/mixerStore";
import { usePipelineStore } from "@/stores/pipelineStore";
import { audioEngine } from "@/audio/AudioEngine";
import TransportControls from "./TransportControls";
import TrackRow from "./Track";
import RemixPanel from "./RemixPanel";
import IterationLog from "./IterationLog";
import type { Track, Project } from "@/types";

interface DAWLayoutProps {
  project: Project;
}

export default function DAWLayout({ project }: DAWLayoutProps) {
  const [tracks, setTracks] = useState<Track[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const initTracks = useMixerStore((s) => s.initTracks);
  const pipelineStage = usePipelineStore((s) => s.stage);

  const loadTracks = useCallback(async (projectId: string) => {
    setLoading(true);
    setError(null);

    try {
      const fetchedTracks = await api.fetchTracks(projectId);

      setTracks(fetchedTracks);

      // Determine which tracks to actually play:
      // If remix tracks exist, find the latest iteration and only play those.
      // Otherwise play the original stems.
      const remixed = fetchedTracks.filter((t) => t.type === "processed" || t.type === "generated");
      const stems = fetchedTracks.filter((t) => t.type === "stem" || t.type === "original");

      let playableTracks: Track[];
      if (remixed.length > 0) {
        const maxIter = Math.max(...remixed.map((t) => t.iteration));
        playableTracks = remixed.filter((t) => t.iteration === maxIter);
      } else {
        playableTracks = stems;
      }

      initTracks(playableTracks);

      // Stop any existing playback before loading new audio
      audioEngine.dispose();

      await Promise.all(
        playableTracks.map((track) =>
          audioEngine.loadTrack(
            track.id,
            api.getAudioUrl(projectId, track.id),
          ),
        ),
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load tracks");
    } finally {
      setLoading(false);
    }
  }, [initTracks]);

  // Initial load
  useEffect(() => {
    void loadTracks(project.id);

    return () => {
      audioEngine.stop();
    };
  }, [project.id, loadTracks]);

  // Re-fetch tracks when a remix completes
  useEffect(() => {
    if (pipelineStage === "complete") {
      void loadTracks(project.id);
    }
  }, [pipelineStage, project.id, loadTracks]);

  const handleRemixStarted = useCallback(() => {
    // Pipeline store will update via WebSocket; project page handles status polling
  }, []);

  // Determine which tracks are actually loaded in the audio engine
  const allRemixed = tracks.filter((t) => t.type === "processed" || t.type === "generated");
  const hasRemix = allRemixed.length > 0;
  const maxIter = hasRemix ? Math.max(...allRemixed.map((t) => t.iteration)) : -1;

  // Show only the latest iteration's remix tracks, or stems if no remix
  const stemTracks = tracks.filter((t) => t.type === "stem" || t.type === "original");
  const remixTracks = allRemixed.filter((t) => t.iteration === maxIter);

  if (loading) {
    return (
      <div className="flex flex-col items-center justify-center gap-4 rounded-2xl border border-zinc-800 bg-zinc-900/50 py-20">
        <div className="h-8 w-8 animate-spin rounded-full border-2 border-zinc-700 border-t-violet-500" aria-label="Loading tracks" />
        <p className="text-sm text-zinc-400">Loading tracks...</p>
      </div>
    );
  }

  if (error) {
    return (
      <div className="flex flex-col items-center justify-center gap-3 rounded-2xl border border-red-900/50 bg-red-950/20 py-20 text-center">
        <p className="font-medium text-red-300">Failed to load tracks</p>
        <p className="text-sm text-zinc-500">{error}</p>
      </div>
    );
  }

  if (tracks.length === 0) {
    return (
      <div className="flex flex-col items-center justify-center gap-3 rounded-2xl border border-zinc-800 bg-zinc-900/50 py-20 text-center">
        <p className="text-sm text-zinc-500">No tracks found for this project.</p>
      </div>
    );
  }

  return (
    <div className="flex flex-col overflow-hidden rounded-2xl border border-zinc-800 bg-zinc-900">
      {/* Sticky transport bar */}
      <TransportControls project={project} />

      {/* Remix panel — collapsible, above track list */}
      <RemixPanel projectId={project.id} onRemixStarted={handleRemixStarted} />

      {/* Track list */}
      <div className="flex flex-col">
        {/* Remixed tracks (shown first when present) */}
        {remixTracks.length > 0 && (
          <>
            <div className="flex items-center gap-2 bg-zinc-950/40 px-4 py-1.5">
              <span className="text-[10px] font-semibold uppercase tracking-widest text-violet-400">
                Remix (iteration {maxIter + 1})
              </span>
            </div>
            <div className="flex flex-col divide-y-0">
              {remixTracks.map((track) => (
                <TrackRow key={track.id} track={track} projectId={project.id} />
              ))}
            </div>
          </>
        )}

        {/* Original stem tracks */}
        {stemTracks.length > 0 && (
          <>
            {remixTracks.length > 0 && (
              <div className="flex items-center gap-2 border-t border-zinc-800 bg-zinc-950/40 px-4 py-1.5">
                <span className="text-[10px] font-semibold uppercase tracking-widest text-zinc-600">
                  Original Stems (not playing)
                </span>
              </div>
            )}
            <div className={["flex flex-col divide-y-0", hasRemix ? "opacity-40 pointer-events-none" : ""].join(" ")}>
              {stemTracks.map((track) => (
                <TrackRow key={track.id} track={track} projectId={project.id} />
              ))}
            </div>
          </>
        )}
      </div>

      {/* Iteration log — collapsible, below track list */}
      <IterationLog projectId={project.id} />
    </div>
  );
}
