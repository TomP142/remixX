import { create } from "zustand";
import type { PipelineStage } from "@/types";

interface PipelineState {
  stage: PipelineStage;
  progress: number;
  message: string;
  connected: boolean;
  setMessage: (stage: PipelineStage, progress: number, message: string) => void;
  setConnected: (connected: boolean) => void;
  reset: () => void;
}

export const usePipelineStore = create<PipelineState>((set) => ({
  stage: "idle",
  progress: 0,
  message: "",
  connected: false,

  setMessage: (stage: PipelineStage, progress: number, message: string) => {
    set({ stage, progress, message });
  },

  setConnected: (connected: boolean) => {
    set({ connected });
  },

  reset: () => {
    set({ stage: "idle", progress: 0, message: "", connected: false });
  },
}));
