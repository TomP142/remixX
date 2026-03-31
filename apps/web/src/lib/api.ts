import type { Project, Track, WaveformData } from "@/types";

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
};
