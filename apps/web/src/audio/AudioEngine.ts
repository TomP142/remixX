// Singleton Web Audio API engine for multi-track DAW playback.
// Uses HTMLAudioElement + MediaElementSourceNode for streaming playback
// (no need to download entire files into memory).

import { useTransportStore } from "@/stores/transportStore";
import { useMixerStore } from "@/stores/mixerStore";

function dbToGain(db: number): number {
  return Math.pow(10, db / 20);
}

function panToLinear(pan: number): number {
  return Math.max(-1, Math.min(1, pan / 100));
}

interface TrackNodes {
  audio: HTMLAudioElement;
  source: MediaElementAudioSourceNode;
  gain: GainNode;
  panner: StereoPannerNode;
  loaded: boolean;
}

class AudioEngine {
  private context: AudioContext | null = null;
  private masterGain: GainNode | null = null;
  private tracks: Map<string, TrackNodes> = new Map();
  private rafId: number | null = null;
  private playing = false;

  private ensureContext(): AudioContext {
    if (!this.context || this.context.state === "closed") {
      this.context = new AudioContext();
      this.masterGain = this.context.createGain();
      this.masterGain.connect(this.context.destination);
    }
    return this.context;
  }

  async loadTrack(id: string, url: string): Promise<void> {
    const ctx = this.ensureContext();

    // Tear down existing nodes for this track if reloading
    const existing = this.tracks.get(id);
    if (existing) {
      existing.audio.onerror = null;
      existing.audio.pause();
      existing.audio.removeAttribute("src");
      existing.source.disconnect();
      existing.gain.disconnect();
      existing.panner.disconnect();
    }

    const audio = new Audio();
    audio.crossOrigin = "anonymous";
    audio.preload = "auto";

    const gain = ctx.createGain();
    const panner = ctx.createStereoPanner();
    const source = ctx.createMediaElementSource(audio);
    source.connect(gain);
    gain.connect(panner);
    panner.connect(this.masterGain!);

    const trackNodes: TrackNodes = { audio, source, gain, panner, loaded: false };
    this.tracks.set(id, trackNodes);

    // Apply current mixer state
    const mixerState = useMixerStore.getState().tracks[id];
    if (mixerState) {
      const effectiveMute = useMixerStore.getState().getEffectiveMute(id);
      gain.gain.value = effectiveMute ? 0 : dbToGain(mixerState.volume_db);
      panner.pan.value = panToLinear(mixerState.pan);
    }

    // Load the audio
    return new Promise<void>((resolve) => {
      audio.addEventListener("canplaythrough", () => {
        trackNodes.loaded = true;
        // Extend global duration to the longest track
        if (audio.duration && isFinite(audio.duration)) {
          const transportStore = useTransportStore.getState();
          if (audio.duration > transportStore.duration) {
            transportStore.setDuration(audio.duration);
          }
        }
        resolve();
      }, { once: true });

      audio.addEventListener("error", () => {
        const err = audio.error;
        // code 4 = MEDIA_ERR_SRC_NOT_SUPPORTED (actual failure)
        // other codes or empty errors during buffering can be ignored
        if (err?.code === 4) {
          console.error(
            `AudioEngine: failed to load track ${id}:`,
            `code=${err.code} message="${err.message}"`
          );
        } else {
          console.warn(`AudioEngine: transient load error for track ${id}, may recover`);
        }
        resolve(); // Don't block other tracks
      }, { once: true });

      // Timeout fallback — don't wait forever
      setTimeout(() => {
        if (!trackNodes.loaded) {
          trackNodes.loaded = true; // Mark as ready even if not fully buffered
          if (audio.duration && isFinite(audio.duration)) {
            const transportStore = useTransportStore.getState();
            if (audio.duration > transportStore.duration) {
              transportStore.setDuration(audio.duration);
            }
          }
          resolve();
        }
      }, 10000);

      audio.src = url;
      audio.load();
    });
  }

  async play(): Promise<void> {
    if (this.playing) return;
    const ctx = this.ensureContext();

    if (ctx.state === "suspended") {
      await ctx.resume();
    }

    this.playing = true;

    const playPromises: Promise<void>[] = [];
    for (const [id, track] of this.tracks) {
      if (!track.loaded) continue;

      const effectiveMute = useMixerStore.getState().getEffectiveMute(id);
      const mixerState = useMixerStore.getState().tracks[id];
      track.gain.gain.value = effectiveMute ? 0 : (mixerState ? dbToGain(mixerState.volume_db) : 1);

      playPromises.push(
        track.audio.play().catch((err) => {
          console.error(`AudioEngine: play failed for track ${id}:`, err);
        })
      );
    }

    await Promise.all(playPromises);

    useTransportStore.getState().play();
    this.startRaf();
  }

  pause(): void {
    if (!this.playing) return;

    for (const track of this.tracks.values()) {
      track.audio.pause();
    }

    this.playing = false;
    this.stopRaf();
    useTransportStore.getState().pause();
    useTransportStore.getState().setCurrentTime(this.getCurrentPosition());
  }

  stop(): void {
    for (const track of this.tracks.values()) {
      track.audio.pause();
      track.audio.currentTime = 0;
    }

    this.playing = false;
    this.stopRaf();
    useTransportStore.getState().stop();
  }

  seek(time: number): void {
    const seekTime = Math.max(0, time);

    for (const track of this.tracks.values()) {
      if (isFinite(track.audio.duration) && seekTime <= track.audio.duration) {
        track.audio.currentTime = seekTime;
      }
    }

    useTransportStore.getState().seek(seekTime);
  }

  setVolume(trackId: string, db: number): void {
    const track = this.tracks.get(trackId);
    if (!track) return;
    const effectiveMute = useMixerStore.getState().getEffectiveMute(trackId);
    if (!effectiveMute) {
      track.gain.gain.value = dbToGain(db);
    }
  }

  setPan(trackId: string, value: number): void {
    const track = this.tracks.get(trackId);
    if (!track) return;
    track.panner.pan.value = panToLinear(value);
  }

  setMute(trackId: string, muted: boolean): void {
    const track = this.tracks.get(trackId);
    if (!track) return;
    if (muted) {
      track.gain.gain.value = 0;
    } else {
      const mixerState = useMixerStore.getState().tracks[trackId];
      track.gain.gain.value = mixerState ? dbToGain(mixerState.volume_db) : 1;
    }
  }

  setSolo(_trackId: string, _solo: boolean): void {
    for (const [id, track] of this.tracks) {
      const effectiveMute = useMixerStore.getState().getEffectiveMute(id);
      const mixerState = useMixerStore.getState().tracks[id];
      track.gain.gain.value = effectiveMute ? 0 : (mixerState ? dbToGain(mixerState.volume_db) : 1);
    }
  }

  private getCurrentPosition(): number {
    // Use the first loaded track's currentTime as the reference
    for (const track of this.tracks.values()) {
      if (track.loaded) {
        return track.audio.currentTime;
      }
    }
    return 0;
  }

  private startRaf(): void {
    const tick = () => {
      if (!this.playing) return;

      const pos = this.getCurrentPosition();
      const duration = useTransportStore.getState().duration;

      useTransportStore.getState().setCurrentTime(pos);

      if (duration > 0 && pos >= duration) {
        this.stop();
        return;
      }

      this.rafId = requestAnimationFrame(tick);
    };

    this.rafId = requestAnimationFrame(tick);
  }

  private stopRaf(): void {
    if (this.rafId !== null) {
      cancelAnimationFrame(this.rafId);
      this.rafId = null;
    }
  }

  dispose(): void {
    this.stop();
    for (const track of this.tracks.values()) {
      // Remove event listeners before clearing src to avoid spurious error events
      track.audio.onerror = null;
      track.audio.pause();
      track.audio.removeAttribute("src");
      track.audio.load(); // reset the element
      track.source.disconnect();
      track.gain.disconnect();
      track.panner.disconnect();
    }
    this.tracks.clear();
    void this.context?.close();
    this.context = null;
    this.masterGain = null;
  }
}

// Module-level singleton — import this, never `new AudioEngine()`
export const audioEngine = new AudioEngine();
