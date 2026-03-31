// Singleton Web Audio API engine for multi-track DAW playback.
// Export the module-level `audioEngine` instance — never instantiate per component.

import { useTransportStore } from "@/stores/transportStore";
import { useMixerStore } from "@/stores/mixerStore";

function dbToGain(db: number): number {
  return Math.pow(10, db / 20);
}

// Pan value from mixer store is -100 to +100; StereoPannerNode expects -1 to +1.
function panToLinear(pan: number): number {
  return Math.max(-1, Math.min(1, pan / 100));
}

interface TrackNodes {
  source: AudioBufferSourceNode | null;
  gain: GainNode;
  panner: StereoPannerNode;
  buffer: AudioBuffer | null;
}

class AudioEngine {
  private context: AudioContext | null = null;
  private masterGain: GainNode | null = null;
  private tracks: Map<string, TrackNodes> = new Map();
  private startTime = 0;   // AudioContext time when playback last started
  private offsetTime = 0;  // Transport position at last play/seek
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

    let buffer: AudioBuffer;
    try {
      const response = await fetch(url);
      if (!response.ok) throw new Error(`HTTP ${response.status}: ${response.statusText}`);
      const arrayBuffer = await response.arrayBuffer();
      buffer = await ctx.decodeAudioData(arrayBuffer);
    } catch (err) {
      console.error(`AudioEngine: failed to load track ${id}:`, err);
      return;
    }

    // Tear down existing nodes for this track if reloading
    const existing = this.tracks.get(id);
    if (existing) {
      try { existing.source?.stop(); } catch { /* already ended */ }
      existing.source?.disconnect();
      existing.gain.disconnect();
      existing.panner.disconnect();
    }

    const gain = ctx.createGain();
    const panner = ctx.createStereoPanner();
    gain.connect(panner);
    panner.connect(this.masterGain!);

    this.tracks.set(id, { source: null, gain, panner, buffer });

    // Apply current mixer state
    const mixerTracks = useMixerStore.getState().tracks;
    const mixerState = mixerTracks[id];
    if (mixerState) {
      const effectiveMute = useMixerStore.getState().getEffectiveMute(id);
      gain.gain.value = effectiveMute ? 0 : dbToGain(mixerState.volume_db);
      panner.pan.value = panToLinear(mixerState.pan);
    }

    // Extend global duration to the longest track
    const transportStore = useTransportStore.getState();
    if (buffer.duration > transportStore.duration) {
      transportStore.setDuration(buffer.duration);
    }
  }

  async play(): Promise<void> {
    if (this.playing) return;
    const ctx = this.ensureContext();

    if (ctx.state === "suspended") {
      await ctx.resume();
    }

    this.startTime = ctx.currentTime;
    this.playing = true;

    for (const [id, track] of this.tracks) {
      if (!track.buffer) continue;
      if (this.offsetTime >= track.buffer.duration) continue;

      const source = ctx.createBufferSource();
      source.buffer = track.buffer;
      source.connect(track.gain);
      source.start(0, this.offsetTime);
      track.source = source;

      const effectiveMute = useMixerStore.getState().getEffectiveMute(id);
      const mixerState = useMixerStore.getState().tracks[id];
      track.gain.gain.value = effectiveMute ? 0 : (mixerState ? dbToGain(mixerState.volume_db) : 1);
    }

    useTransportStore.getState().play();
    this.startRaf();
  }

  pause(): void {
    if (!this.playing) return;

    this.offsetTime = this.getCurrentPosition();

    for (const track of this.tracks.values()) {
      try { track.source?.stop(); } catch { /* already ended */ }
      track.source?.disconnect();
      track.source = null;
    }

    this.playing = false;
    this.stopRaf();
    useTransportStore.getState().pause();
    useTransportStore.getState().setCurrentTime(this.offsetTime);
  }

  stop(): void {
    for (const track of this.tracks.values()) {
      try { track.source?.stop(); } catch { /* already ended */ }
      track.source?.disconnect();
      track.source = null;
    }

    this.playing = false;
    this.offsetTime = 0;
    this.stopRaf();
    useTransportStore.getState().stop();
  }

  seek(time: number): void {
    const wasPlaying = this.playing;

    if (wasPlaying) {
      for (const track of this.tracks.values()) {
        try { track.source?.stop(); } catch { /* already ended */ }
        track.source?.disconnect();
        track.source = null;
      }
      this.playing = false;
      this.stopRaf();
    }

    this.offsetTime = Math.max(0, time);
    useTransportStore.getState().seek(this.offsetTime);

    if (wasPlaying) {
      void this.play();
    }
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
    // Re-evaluate effective mute for every track
    for (const [id, track] of this.tracks) {
      const effectiveMute = useMixerStore.getState().getEffectiveMute(id);
      const mixerState = useMixerStore.getState().tracks[id];
      track.gain.gain.value = effectiveMute ? 0 : (mixerState ? dbToGain(mixerState.volume_db) : 1);
    }
  }

  private getCurrentPosition(): number {
    if (!this.context || !this.playing) return this.offsetTime;
    return this.offsetTime + (this.context.currentTime - this.startTime);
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
    this.tracks.clear();
    void this.context?.close();
    this.context = null;
    this.masterGain = null;
  }
}

// Module-level singleton — import this, never `new AudioEngine()`
export const audioEngine = new AudioEngine();
