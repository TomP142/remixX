import { create } from "zustand";

interface TransportState {
  playing: boolean;
  paused: boolean;
  currentTime: number;
  duration: number;
  play: () => void;
  pause: () => void;
  stop: () => void;
  seek: (time: number) => void;
  setCurrentTime: (time: number) => void;
  setDuration: (duration: number) => void;
}

export const useTransportStore = create<TransportState>((set) => ({
  playing: false,
  paused: false,
  currentTime: 0,
  duration: 0,

  play: () => set({ playing: true, paused: false }),

  pause: () => set({ playing: false, paused: true }),

  stop: () => set({ playing: false, paused: false, currentTime: 0 }),

  seek: (time: number) => set({ currentTime: time }),

  setCurrentTime: (time: number) => set({ currentTime: time }),

  setDuration: (duration: number) => set({ duration }),
}));
