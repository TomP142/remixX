import { create } from "zustand";
import type { Project } from "@/types";
import { api } from "@/lib/api";

interface ProjectStore {
  projects: Project[];
  currentProject: Project | null;
  loading: boolean;
  error: string | null;
  fetchProjects: () => Promise<void>;
  fetchProject: (id: string) => Promise<void>;
  uploadProject: (file: File, name: string, prompt?: string) => Promise<Project>;
}

export const useProjectStore = create<ProjectStore>((set) => ({
  projects: [],
  currentProject: null,
  loading: false,
  error: null,

  fetchProjects: async () => {
    set({ loading: true, error: null });
    try {
      const projects = await api.getProjects();
      set({ projects, loading: false });
    } catch (err) {
      set({ error: err instanceof Error ? err.message : "Unknown error", loading: false });
    }
  },

  fetchProject: async (id: string) => {
    set({ loading: true, error: null });
    try {
      const project = await api.getProject(id);
      set({ currentProject: project, loading: false });
    } catch (err) {
      set({ error: err instanceof Error ? err.message : "Unknown error", loading: false });
    }
  },

  uploadProject: async (file: File, name: string, prompt?: string) => {
    set({ loading: true, error: null });
    try {
      const project = await api.uploadProject(file, name, prompt);
      set((state) => ({ projects: [project, ...state.projects], loading: false }));
      return project;
    } catch (err) {
      set({ error: err instanceof Error ? err.message : "Unknown error", loading: false });
      throw err;
    }
  },
}));
