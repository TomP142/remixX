"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useMixerStore } from "@/stores/mixerStore";
import { audioEngine } from "@/audio/AudioEngine";
import TransportControls from "./TransportControls";
import TrackRow from "./Track";
import type { Track, Project } from "@/types";

interface DAWLayoutProps {
  project: Project;
}

export default function DAWLayout({ project }: DAWLayoutProps) {
  const [tracks, setTracks] = useState<Track[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const initTracks = useMixerStore((s) => s.initTracks);

  useEffect(() => {
    let cancelled = false;

    async function load() {
      setLoading(true);
      setError(null);

      try {
        const fetchedTracks = await api.fetchTracks(project.id);
        if (cancelled) return;

        setTracks(fetchedTracks);

        // Initialise mixer store with per-track defaults from the API
        initTracks(fetchedTracks);

        // Load audio into the engine in parallel
        await Promise.all(
          fetchedTracks.map((track) =>
            audioEngine.loadTrack(
              track.id,
              api.getAudioUrl(project.id, track.id),
            ),
          ),
        );
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Failed to load tracks");
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    void load();

    return () => {
      cancelled = true;
      // Stop playback when DAW unmounts
      audioEngine.stop();
    };
  }, [project.id, initTracks]);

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

      {/* Track list */}
      <div className="flex flex-col divide-y-0">
        {tracks.map((track) => (
          <TrackRow key={track.id} track={track} projectId={project.id} />
        ))}
      </div>
    </div>
  );
}
