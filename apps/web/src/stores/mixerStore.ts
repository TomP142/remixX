import { create } from "zustand";
import type { Track } from "@/types";

interface TrackMixState {
  volume_db: number;
  pan: number;
  mute: boolean;
  solo: boolean;
}

interface MixerState {
  tracks: Record<string, TrackMixState>;
  initTracks: (tracks: Track[]) => void;
  setVolume: (trackId: string, db: number) => void;
  setPan: (trackId: string, pan: number) => void;
  toggleMute: (trackId: string) => void;
  toggleSolo: (trackId: string) => void;
  getEffectiveMute: (trackId: string) => boolean;
}

export const useMixerStore = create<MixerState>((set, get) => ({
  tracks: {},

  initTracks: (tracks: Track[]) => {
    const trackMap: Record<string, TrackMixState> = {};
    for (const track of tracks) {
      trackMap[track.id] = {
        volume_db: track.volume_db,
        pan: track.pan,
        mute: track.mute,
        solo: track.solo,
      };
    }
    set({ tracks: trackMap });
  },

  setVolume: (trackId: string, db: number) => {
    set((state) => ({
      tracks: {
        ...state.tracks,
        [trackId]: { ...state.tracks[trackId], volume_db: db },
      },
    }));
  },

  setPan: (trackId: string, pan: number) => {
    set((state) => ({
      tracks: {
        ...state.tracks,
        [trackId]: { ...state.tracks[trackId], pan },
      },
    }));
  },

  toggleMute: (trackId: string) => {
    set((state) => ({
      tracks: {
        ...state.tracks,
        [trackId]: {
          ...state.tracks[trackId],
          mute: !state.tracks[trackId]?.mute,
        },
      },
    }));
  },

  toggleSolo: (trackId: string) => {
    set((state) => ({
      tracks: {
        ...state.tracks,
        [trackId]: {
          ...state.tracks[trackId],
          solo: !state.tracks[trackId]?.solo,
        },
      },
    }));
  },

  getEffectiveMute: (trackId: string) => {
    const { tracks } = get();
    const track = tracks[trackId];
    if (!track) return false;

    const anySoloed = Object.values(tracks).some((t) => t.solo);
    if (anySoloed) {
      // When any track is soloed, only soloed tracks play
      return !track.solo;
    }
    return track.mute;
  },
}));
