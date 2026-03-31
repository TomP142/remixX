export type ProjectStatus =
  | "uploading"
  | "analyzing"
  | "separating"
  | "planning"
  | "remixing"
  | "evaluating"
  | "complete"
  | "failed";

export type TrackType = "original" | "stem" | "generated" | "processed";

export interface Project {
  id: string;
  name: string;
  prompt: string | null;
  status: ProjectStatus;
  original_filename: string;
  bpm: number | null;
  key: string | null;
  time_signature: string | null;
  current_iteration: number;
  created_at: string;
}

export interface Track {
  id: string;
  project_id: string;
  name: string;
  type: TrackType;
  file_path: string;
  waveform_path: string | null;
  duration: number | null;
  volume_db: number;
  pan: number;
  mute: boolean;
  solo: boolean;
  iteration: number;
}

export interface WaveformData {
  peaks: number[];
  length: number;
  sample_rate: number;
  channels: number;
}

export type PipelineStage =
  | "idle"
  | "uploading"
  | "analyzing"
  | "separating"
  | "generating_waveforms"
  | "remixing"
  | "evaluating"
  | "complete"
  | "failed";

export interface PipelineMessage {
  stage: PipelineStage;
  progress: number;
  message: string;
}
