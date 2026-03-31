import type { Project, Track, WaveformData, Evaluation, RemixPlan } from "@/types";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export const api = {
  async uploadProject(file: File, name: string, prompt?: string): Promise<Project> {
    const formData = new FormData();
    formData.append("file", file);
    formData.append("name", name);
    if (prompt) formData.append("prompt", prompt);
    const res = await fetch(`${API_URL}/api/projects`, { method: "POST", body: formData });
    if (!res.ok) throw new Error(`Upload failed: ${res.statusText}`);
    return res.json() as Promise<Project>;
  },

  async getProjects(): Promise<Project[]> {
    const res = await fetch(`${API_URL}/api/projects`);
    if (!res.ok) throw new Error(`Failed to fetch projects: ${res.statusText}`);
    return res.json() as Promise<Project[]>;
  },

  async getProject(id: string): Promise<Project> {
    const res = await fetch(`${API_URL}/api/projects/${id}`);
    if (!res.ok) throw new Error(`Failed to fetch project: ${res.statusText}`);
    return res.json() as Promise<Project>;
  },

  async fetchTracks(projectId: string): Promise<Track[]> {
    const res = await fetch(`${API_URL}/api/projects/${projectId}/tracks`);
    if (!res.ok) throw new Error(`Failed to fetch tracks: ${res.statusText}`);
    return res.json() as Promise<Track[]>;
  },

  async fetchWaveform(projectId: string, trackId: string): Promise<WaveformData> {
    const res = await fetch(`${API_URL}/api/projects/${projectId}/tracks/${trackId}/waveform`);
    if (!res.ok) throw new Error(`Failed to fetch waveform: ${res.statusText}`);
    return res.json() as Promise<WaveformData>;
  },

  getAudioUrl(projectId: string, trackId: string): string {
    return `${API_URL}/api/projects/${projectId}/tracks/${trackId}/audio`;
  },

  async startRemix(projectId: string, prompt?: string): Promise<{ task_id: string; message: string }> {
    const body: Record<string, string> = {};
    if (prompt) body.prompt = prompt;
    const res = await fetch(`${API_URL}/api/projects/${projectId}/remix`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (!res.ok) throw new Error(`Failed to start remix: ${res.statusText}`);
    return res.json() as Promise<{ task_id: string; message: string }>;
  },

  async fetchEvaluations(projectId: string): Promise<Evaluation[]> {
    const res = await fetch(`${API_URL}/api/projects/${projectId}/evaluations`);
    if (!res.ok) throw new Error(`Failed to fetch evaluations: ${res.statusText}`);
    return res.json() as Promise<Evaluation[]>;
  },

  async fetchRemixPlan(projectId: string): Promise<RemixPlan> {
    const res = await fetch(`${API_URL}/api/projects/${projectId}/remix-plan`);
    if (!res.ok) throw new Error(`Failed to fetch remix plan: ${res.statusText}`);
    return res.json() as Promise<RemixPlan>;
  },
};
