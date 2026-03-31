"use client";

import { useState, useEffect } from "react";

interface RemixPromptProps {
  onSubmit: (name: string, prompt: string) => void;
  disabled?: boolean;
  fileName?: string;
}

function stripExtension(filename: string): string {
  return filename.replace(/\.[^/.]+$/, "");
}

export default function RemixPrompt({ onSubmit, disabled = false, fileName }: RemixPromptProps) {
  const [name, setName] = useState("");
  const [prompt, setPrompt] = useState("");

  useEffect(() => {
    if (fileName) {
      setName(stripExtension(fileName));
    }
  }, [fileName]);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const trimmedName = name.trim();
    const trimmedPrompt = prompt.trim();
    if (!trimmedName) return;
    onSubmit(trimmedName, trimmedPrompt);
  };

  return (
    <form
      onSubmit={handleSubmit}
      className="flex flex-col gap-4 w-full"
      aria-label="Remix details"
    >
      <div className="flex flex-col gap-1">
        <label htmlFor="remix-name" className="text-sm font-medium text-zinc-400">
          Project name
        </label>
        <input
          id="remix-name"
          type="text"
          value={name}
          onChange={(e) => setName(e.target.value)}
          disabled={disabled}
          placeholder="My remix"
          required
          className={[
            "w-full rounded-lg border bg-zinc-900 px-4 py-3 text-zinc-100",
            "placeholder:text-zinc-600 outline-none transition-colors",
            "border-zinc-700 focus:border-violet-500",
            "disabled:cursor-not-allowed disabled:opacity-50",
          ].join(" ")}
        />
      </div>

      <div className="flex flex-col gap-1">
        <label htmlFor="remix-prompt" className="text-sm font-medium text-zinc-400">
          Remix description
        </label>
        <input
          id="remix-prompt"
          type="text"
          value={prompt}
          onChange={(e) => setPrompt(e.target.value)}
          disabled={disabled}
          placeholder="Describe your remix... (e.g., 'remix into drum & bass')"
          className={[
            "w-full rounded-lg border bg-zinc-900 px-4 py-3 text-zinc-100",
            "placeholder:text-zinc-600 outline-none transition-colors",
            "border-zinc-700 focus:border-violet-500",
            "disabled:cursor-not-allowed disabled:opacity-50",
          ].join(" ")}
        />
      </div>

      <button
        type="submit"
        disabled={disabled || !name.trim()}
        className={[
          "mt-1 w-full rounded-lg px-6 py-3 font-semibold text-white transition-colors",
          "bg-violet-600 hover:bg-violet-500 active:bg-violet-700",
          "disabled:cursor-not-allowed disabled:opacity-50 disabled:hover:bg-violet-600",
          "focus-visible:outline focus-visible:outline-2 focus-visible:outline-violet-400",
        ].join(" ")}
      >
        {disabled ? "Uploading..." : "Start Remix"}
      </button>
    </form>
  );
}
