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
  | "planning"
  | "remixing"
  | "evaluating"
  | "iterating"
  | "complete"
  | "failed";

export interface PipelineMessage {
  stage: PipelineStage;
  progress: number;
  message: string;
}

export interface Evaluation {
  id: string;
  project_id: string;
  iteration: number;
  objective_scores: Record<string, number> | null;
  subjective_scores: Record<string, number> | null;
  feedback: string | null;
  passed: boolean;
}

export interface RemixPlan {
  id: string;
  project_id: string;
  iteration: number;
  plan_json: {
    target_bpm: number;
    target_key: string | null;
    genre: string;
    per_stem_transforms: Record<string, {
      effects: Array<{ type: string; params: Record<string, number> }>;
      volume_db: number;
      time_stretch: boolean;
      pitch_shift_semitones: number;
    }>;
    generate_parts: Array<{
      name: string;
      prompt: string;
      duration_seconds: number;
      volume_db: number;
    }>;
  };
}

export interface RemixRequest {
  prompt?: string;
}
