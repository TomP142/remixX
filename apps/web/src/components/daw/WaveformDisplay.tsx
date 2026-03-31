"use client";

import { useEffect, useRef } from "react";
import { audioEngine } from "@/audio/AudioEngine";
import { useTransportStore } from "@/stores/transportStore";

interface WaveformDisplayProps {
  peaks: number[];
  width: number;
  height: number;
  currentTime: number;
  duration: number;
  color?: string;
}

export default function WaveformDisplay({
  peaks,
  width,
  height,
  currentTime,
  duration,
  color = "#8b5cf6",
}: WaveformDisplayProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  // Draw waveform bars and playhead
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;

    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const dpr = window.devicePixelRatio || 1;
    canvas.width = width * dpr;
    canvas.height = height * dpr;
    canvas.style.width = `${width}px`;
    canvas.style.height = `${height}px`;
    ctx.scale(dpr, dpr);

    ctx.clearRect(0, 0, width, height);

    if (peaks.length === 0) return;

    const midY = height / 2;
    const barCount = peaks.length;
    const barWidth = Math.max(1, width / barCount);
    const gap = barWidth > 3 ? 1 : 0;
    const effectiveBarWidth = barWidth - gap;

    ctx.fillStyle = color;

    for (let i = 0; i < barCount; i++) {
      const peak = Math.abs(peaks[i] ?? 0);
      // Clamp peak to 0-1, then scale to half the canvas height
      const barHeight = Math.max(1, peak * midY);
      const x = i * barWidth;

      // Draw mirrored bars (top half and bottom half)
      ctx.fillRect(x, midY - barHeight, effectiveBarWidth, barHeight);
      ctx.fillRect(x, midY, effectiveBarWidth, barHeight);
    }

    // Draw playhead
    if (duration > 0) {
      const playheadX = (currentTime / duration) * width;
      ctx.fillStyle = "#8b5cf6";
      ctx.globalAlpha = 0.9;
      ctx.fillRect(playheadX - 1, 0, 2, height);
      ctx.globalAlpha = 1;
    }
  }, [peaks, width, height, currentTime, duration, color]);

  const handleClick = (e: React.MouseEvent<HTMLCanvasElement>) => {
    const canvas = canvasRef.current;
    if (!canvas || duration <= 0) return;

    const rect = canvas.getBoundingClientRect();
    const x = e.clientX - rect.left;
    const ratio = Math.max(0, Math.min(1, x / rect.width));
    const seekTime = ratio * duration;

    useTransportStore.getState().seek(seekTime);
    audioEngine.seek(seekTime);
  };

  return (
    <canvas
      ref={canvasRef}
      onClick={handleClick}
      className="cursor-pointer rounded"
      style={{ width, height, display: "block" }}
      aria-label="Waveform display — click to seek"
    />
  );
}
