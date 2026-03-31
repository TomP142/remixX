"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import UploadZone from "@/components/upload/UploadZone";
import RemixPrompt from "@/components/upload/RemixPrompt";
import { useProjectStore } from "@/stores/projectStore";

export default function HomePage() {
  const router = useRouter();
  const uploadProject = useProjectStore((s) => s.uploadProject);
  const loading = useProjectStore((s) => s.loading);
  const error = useProjectStore((s) => s.error);

  const [selectedFile, setSelectedFile] = useState<File | null>(null);

  const handleFileSelect = (file: File) => {
    setSelectedFile(file);
  };

  const handleSubmit = async (name: string, prompt: string) => {
    if (!selectedFile) return;
    try {
      const project = await uploadProject(selectedFile, name, prompt || undefined);
      router.push(`/project/${project.id}`);
    } catch {
      // error is set in store
    }
  };

  return (
    <main className="flex flex-1 flex-col items-center justify-center px-4 py-16">
      <div className="w-full max-w-2xl flex flex-col items-center gap-8">
        {/* Logo */}
        <div className="flex flex-col items-center gap-2 text-center">
          <h1 className="text-6xl font-extrabold tracking-tight bg-gradient-to-r from-violet-400 via-purple-400 to-fuchsia-400 bg-clip-text text-transparent">
            remixX
          </h1>
          <p className="text-lg text-zinc-400 font-medium">AI-Powered Music Remixing</p>
        </div>

        {/* Upload area */}
        <div className="w-full flex flex-col gap-6">
          <UploadZone onFileSelect={handleFileSelect} />

          {selectedFile && (
            <div className="flex flex-col gap-3">
              <div className="flex items-center gap-2 text-sm text-zinc-400">
                <svg
                  xmlns="http://www.w3.org/2000/svg"
                  viewBox="0 0 20 20"
                  fill="currentColor"
                  className="h-4 w-4 text-violet-400 shrink-0"
                  aria-hidden="true"
                >
                  <path
                    fillRule="evenodd"
                    d="M10 18a8 8 0 1 0 0-16 8 8 0 0 0 0 16Zm3.857-9.809a.75.75 0 0 0-1.214-.882l-3.483 4.79-1.88-1.88a.75.75 0 1 0-1.06 1.061l2.5 2.5a.75.75 0 0 0 1.137-.089l4-5.5Z"
                    clipRule="evenodd"
                  />
                </svg>
                <span>
                  <span className="text-zinc-200 font-medium">{selectedFile.name}</span>
                  {" — "}
                  {(selectedFile.size / (1024 * 1024)).toFixed(1)} MB
                </span>
                <button
                  type="button"
                  onClick={() => setSelectedFile(null)}
                  className="ml-auto text-zinc-600 hover:text-zinc-400 transition-colors"
                  aria-label="Remove selected file"
                >
                  <svg
                    xmlns="http://www.w3.org/2000/svg"
                    viewBox="0 0 20 20"
                    fill="currentColor"
                    className="h-4 w-4"
                    aria-hidden="true"
                  >
                    <path d="M6.28 5.22a.75.75 0 0 0-1.06 1.06L8.94 10l-3.72 3.72a.75.75 0 1 0 1.06 1.06L10 11.06l3.72 3.72a.75.75 0 1 0 1.06-1.06L11.06 10l3.72-3.72a.75.75 0 0 0-1.06-1.06L10 8.94 6.28 5.22Z" />
                  </svg>
                </button>
              </div>

              <RemixPrompt
                onSubmit={handleSubmit}
                disabled={loading}
                fileName={selectedFile.name}
              />
            </div>
          )}

          {error && (
            <p className="text-sm text-red-400 text-center" role="alert">
              {error}
            </p>
          )}
        </div>
      </div>
    </main>
  );
}
