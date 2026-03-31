# remixX — Implementation Plan

## What We're Building

A web-based AI-powered music remixing platform. User uploads an MP3, describes a remix, AI fully handles analysis → stem separation → remix planning → execution → evaluation → iteration. Result appears in an FL Studio-style DAW for manual tweaking and export.

## Tech Stack

| Layer | Tech |
|-------|------|
| Frontend | Next.js 15, React 19, Tailwind 4, Zustand, wavesurfer.js, Web Audio API |
| Backend | Python FastAPI, Celery, Redis |
| Database | PostgreSQL (SQLModel/Alembic) |
| AI/Audio | Demucs, AudioCraft/MusicGen, librosa, pedalboard, LLM (remix planning + evaluation) |
| DevOps | Docker Compose, Turborepo (monorepo) |

## Project Structure

```
remixX/
├── apps/
│   ├── web/                  # Next.js frontend
│   │   └── src/
│   │       ├── app/          # App Router (pages)
│   │       ├── components/   # upload/, daw/, progress/, shared/
│   │       ├── stores/       # Zustand stores
│   │       ├── audio/        # Web Audio engine
│   │       ├── hooks/
│   │       └── types/
│   └── api/                  # Python FastAPI backend
│       └── src/
│           ├── routers/      # REST + WebSocket endpoints
│           ├── services/     # Audio/AI processing
│           ├── workers/      # Celery tasks
│           ├── models/       # DB models + schemas
│           └── core/         # Storage, WS manager, DB
├── docker-compose.yml        # Redis + PostgreSQL
└── scripts/
```

---

## Claude Code Tooling

### Subagents (`.claude/agents/`)

| Agent | Model | When to Use |
|-------|-------|-------------|
| `frontend-dev` | sonnet | Any work in `apps/web/` — React components, Zustand stores, Web Audio API, wavesurfer.js, Tailwind styling. Knows DAW component patterns, dark theme conventions, and audio graph architecture. |
| `backend-dev` | sonnet | Any work in `apps/api/` — FastAPI routers, Celery tasks, SQLModel DB models, Pydantic schemas, WebSocket endpoints. Knows thin-router/fat-service pattern and storage abstraction. |
| `audio-engineer` | opus | AI/audio pipeline work — Demucs stem separation, MusicGen generation, librosa analysis, pedalboard effects, remix planning/execution/evaluation. Knows the remix plan JSON schema and evaluation thresholds. |
| `qa-playwright` | sonnet | Visual verification after UI changes. Uses Playwright MCP to launch browser, navigate pages, interact with elements, take screenshots. Reports PASS/FAIL with details. |
| `code-reviewer` | sonnet | Pre-commit review. Checks TypeScript types, Python type hints, security (no secrets, no injection), pattern consistency, and cross-cutting concerns. |

### Skills / Slash Commands (`.claude/skills/`)

| Command | Purpose |
|---------|---------|
| `/dev` | Start all dev services: Docker (Redis + PG), FastAPI (port 8000), Celery worker, Next.js (port 3000) |
| `/test-e2e [page]` | Spawn `qa-playwright` agent to visually verify the app. Optionally focus on a specific page/feature. |
| `/check-api [endpoint]` | Test backend API endpoints with curl. Checks health, CRUD, WebSocket connectivity. |
| `/lint-fix` | Run all linters + auto-fix: Prettier + next lint (frontend), Ruff + mypy (backend) |
| `/new-component <Name> [subdir]` | Scaffold a React component with TypeScript, Tailwind dark theme, proper file placement |
| `/new-service <name>` | Scaffold a Python service in `apps/api/src/services/` with logging, storage, type hints |
| `/new-endpoint <name>` | Scaffold a FastAPI router in `apps/api/src/routers/` with Pydantic models, DI, proper status codes |
| `/status` | Show running services, git history, file counts, phase progress |

### Hooks (`.claude/hooks/`)

| Hook | Event | Behavior |
|------|-------|----------|
| `protect-files.sh` | PreToolUse (Edit\|Write) | Blocks edits to `.env`, lock files, `.git/`, `storage/`. Exit code 2 = blocked. |
| `format-on-save.sh` | PostToolUse (Edit\|Write) | Auto-formats: Prettier for `.ts/.tsx/.js/.json/.css`, Ruff for `.py`. Runs silently. |
| Stop prompt | Stop | Self-check: "Did you complete the task? Any errors? Remind user about `/test-e2e` for UI changes." |

### Workflow

1. Use `/new-component`, `/new-service`, `/new-endpoint` to scaffold new files following conventions
2. Delegate domain work to the appropriate subagent (`frontend-dev`, `backend-dev`, `audio-engineer`)
3. After UI changes: **always** run `/test-e2e` (or spawn `qa-playwright`) and iterate until PASS
4. After backend changes: run `/check-api` to verify endpoints
5. Before committing: spawn `code-reviewer` agent, then `/lint-fix`
6. Use `/status` to check overall progress against plan phases
7. Use `/dev` to start/restart all services

---

## Implementation Phases (Parallelized)

### Phase 1: Foundation (can all run in parallel)

Three independent workstreams that can be built simultaneously:

```
┌─────────────────────┐  ┌──────────────────────┐  ┌────────────────────────┐
│  Stream A: Infra    │  │  Stream B: Backend    │  │  Stream C: Frontend    │
│                     │  │                       │  │                        │
│ • Monorepo setup    │  │ • FastAPI scaffold    │  │ • Next.js scaffold     │
│   (package.json,    │  │ • DB models (Project, │  │ • Tailwind setup       │
│   turbo.json)       │  │   Track, Evaluation,  │  │ • Landing page layout  │
│ • Docker Compose    │  │   RemixPlan)          │  │ • UploadZone component │
│   (Redis + PG)      │  │ • Alembic migrations  │  │ • RemixPrompt component│
│ • .env setup        │  │ • Storage abstraction │  │ • TypeScript types     │
│ • .gitignore        │  │ • Config (pydantic-   │  │ • API client (lib/api) │
│ • download-models   │  │   settings)           │  │ • Basic routing        │
│   script            │  │ • Upload endpoint     │  │   (/ and /project/[id])│
│                     │  │ • Health check        │  │                        │
└─────────────────────┘  └──────────────────────┘  └────────────────────────┘
```

**Integration point**: Upload flow works end-to-end (frontend → API → file storage → DB record).

**✓ Test checklist for Phase 1:**
- [ ] `docker compose up` starts Redis + PostgreSQL without errors
- [ ] `npm run dev` starts the Next.js frontend at localhost:3000
- [ ] `uvicorn src.main:app --reload` starts the API at localhost:8000
- [ ] Visit localhost:3000 — landing page renders with upload zone
- [ ] Drag an MP3 onto the upload zone — file uploads successfully
- [ ] Check localhost:8000/api/projects — the project appears with status and filename
- [ ] Check `storage/projects/` — the uploaded MP3 file is saved on disk
- [ ] Visit localhost:3000/project/{id} — project page loads (even if mostly empty)

---

### Phase 2: Processing Pipeline + DAW Shell (parallel after Phase 1)

Two independent workstreams:

```
┌──────────────────────────────┐  ┌──────────────────────────────────┐
│  Stream D: Audio Services    │  │  Stream E: DAW UI                │
│                              │  │                                  │
│ • analysis.py (librosa:      │  │ • DAWLayout.tsx (main shell)     │
│   BPM, key, structure)       │  │ • Timeline.tsx (horizontal       │
│ • separation.py (Demucs      │  │   scroll, shared playhead)       │
│   stem separation)           │  │ • Track.tsx (single track row)   │
│ • waveform.py (peak          │  │ • WaveformDisplay.tsx            │
│   generation for UI)         │  │   (wavesurfer.js wrapper)        │
│ • Celery task: analyze →     │  │ • TransportControls.tsx          │
│   separate → gen waveforms   │  │   (play/pause/stop/seek)         │
│ • WebSocket progress         │  │ • Mixer.tsx + MixerChannel.tsx   │
│   reporting (Redis pub/sub)  │  │   (faders, mute, solo)           │
│ • Track REST endpoints       │  │ • AudioEngine.ts (Web Audio      │
│ • Audio streaming endpoint   │  │   graph: multi-track playback)   │
│                              │  │ • Zustand stores (project,       │
│                              │  │   transport, mixer, pipeline)    │
│                              │  │ • useWebSocket.ts hook           │
│                              │  │ • PipelineProgress.tsx           │
└──────────────────────────────┘  └──────────────────────────────────┘
```

**Integration point**: Upload MP3 → see stems as waveforms → play/pause/mute individual stems in the DAW.

**✓ Test checklist for Phase 2:**
- [ ] Upload an MP3 → progress bar shows "Analyzing..." then "Separating stems..."
- [ ] WebSocket messages appear in browser dev tools (Network → WS) with stage updates
- [ ] After processing, project page shows analysis results (BPM, key, structure sections)
- [ ] DAW view loads with 4 tracks: vocals, drums, bass, other
- [ ] Each track shows a waveform visualization
- [ ] Click Play → all 4 stems play back in sync
- [ ] Click Pause → playback stops, click Play again → resumes from same position
- [ ] Drag the seek bar → playback jumps to that position
- [ ] Move a track's volume fader → that stem gets louder/quieter in real-time
- [ ] Click Mute on drums → drums go silent, other stems continue
- [ ] Click Solo on vocals → only vocals play
- [ ] Try with 2-3 different MP3s to verify consistency

---

### Phase 3: AI Remix Engine (parallel workstreams after Phase 2)

Three independent services + one UI workstream:

```
┌─────────────────────┐  ┌─────────────────────┐  ┌─────────────────────────┐
│  Stream F: Planner  │  │  Stream G: Executor  │  │  Stream H: Evaluator    │
│                     │  │                      │  │                         │
│ • remix_planner.py  │  │ • effects.py         │  │ • evaluation.py         │
│   (LLM → structured │  │   (pedalboard chain  │  │   (objective: librosa   │
│   JSON remix plan)  │  │   builder from plan) │  │   feature comparison)   │
│ • Plan JSON schema  │  │ • generation.py      │  │ • evaluation.py         │
│ • Delta plan logic  │  │   (MusicGen wrapper, │  │   (subjective: LLM     │
│   for iterations    │  │   melody conditioning│  │   scoring + feedback)   │
│                     │  │ • remix_executor.py  │  │ • Pass/fail threshold   │
│                     │  │   (time-stretch,     │  │   logic                 │
│                     │  │   pitch-shift,       │  │ • Genre target profiles │
│                     │  │   apply effects,     │  │                         │
│                     │  │   mix tracks)        │  │                         │
└─────────────────────┘  └─────────────────────┘  └─────────────────────────┘

┌───────────────────────────────────────────────────────────────────────────┐
│  Stream I: Pipeline Orchestration + UI                                   │
│                                                                          │
│ • Celery task chain: analyze → separate → plan → execute → evaluate →    │
│   iterate (feeds back to plan with delta)                                │
│ • IterationLog.tsx (shows AI eval scores + feedback per iteration)       │
│ • Auto-reload DAW tracks when remix completes                            │
└───────────────────────────────────────────────────────────────────────────┘
```

**Integration point**: Type "remix into drum & bass" → watch real-time progress → hear AI remix in DAW.

**✓ Test checklist for Phase 3:**
- [ ] Type a remix prompt (e.g., "remix this pop song into drum & bass") and click Submit
- [ ] Progress UI shows each stage: Analyzing → Separating → Planning → Remixing → Evaluating
- [ ] If AI iterates, you see iteration count increment and evaluation scores/feedback
- [ ] After completion, DAW reloads with new tracks (processed stems + generated parts)
- [ ] Play the remix — it should sound noticeably different from the original stems
- [ ] Check the iteration log — scores and feedback text are visible
- [ ] The remix BPM should roughly match the target genre (e.g., ~170-175 for DnB)
- [ ] Try different genre prompts (lo-fi, trap, house) — each should produce distinct results
- [ ] Try a vague prompt ("make it more energetic") — AI should still produce a reasonable plan
- [ ] Upload a second song and remix it — verify the system handles multiple projects

---

### Phase 4: Polish (parallel workstreams after Phase 3)

```
┌──────────────────────────┐  ┌──────────────────────────┐
│  Stream J: DAW UX        │  │  Stream K: Export         │
│                          │  │                           │
│ • Zoom controls          │  │ • mixdown.py (server-side │
│ • EffectsRack.tsx        │  │   render with user's mix  │
│ • Knob.tsx, Fader.tsx    │  │   settings)               │
│   (smooth drag)          │  │ • POST /mixdown endpoint  │
│ • MasterMeter.tsx        │  │ • Download MP3 button     │
│   (Canvas VU meter)      │  │ • Proper solo logic       │
│ • Keyboard shortcuts     │  │                           │
└──────────────────────────┘  └──────────────────────────┘
```

**✓ Test checklist for Phase 4:**
- [ ] Zoom in/out on the timeline — waveforms scale, playhead stays accurate
- [ ] EffectsRack shows what effects the AI applied to each track
- [ ] Knobs and faders respond smoothly to click-and-drag (no jank)
- [ ] MasterMeter bounces in real-time during playback (Canvas VU meter)
- [ ] Solo one track, then solo another — first solo deactivates (proper exclusive solo)
- [ ] Adjust mixer settings (volume, pan across tracks) then click "Export"
- [ ] Server renders a mixdown with your custom mix settings
- [ ] Download the MP3 — open it in another player — it sounds correct
- [ ] Keyboard shortcuts work (spacebar for play/pause at minimum)

### Phase 5: Advanced Features

```
┌──────────────────────┐  ┌──────────────────────┐  ┌──────────────────────┐
│ • PianoRoll.tsx      │  │ • Per-track regen     │  │ • User accounts      │
│   (Canvas MIDI       │  │   ("regenerate with   │  │ • Project persistence│
│   editor)            │  │   new prompt")        │  │ • Genre presets      │
│ • Undo/redo system   │  │ • Remix variations    │  │                      │
└──────────────────────┘  └──────────────────────┘  └──────────────────────┘
```

**✓ Test checklist for Phase 5:**
- [ ] Open PianoRoll for a generated MIDI track — grid displays notes
- [ ] Click-drag to create a note, resize it, delete it — interactions feel natural
- [ ] Right-click a track → "Regenerate with new prompt" → track updates while others remain
- [ ] Undo a mixer change → previous state restores; redo brings it back
- [ ] Try genre presets (select "Lo-Fi" from dropdown) → produces reasonable results without typing
- [ ] Create an account, close browser, reopen → projects persist

---

## AI Remix Pipeline Detail

```
Upload MP3
  → Analysis (librosa: BPM, key, structure, spectral features)
  → Stem Separation (Demucs htdemucs_ft → vocals, drums, bass, other)
  → Remix Planning (LLM → JSON: per-stem transforms + new parts to generate)
  → Execution:
      - Time-stretch stems to target BPM (librosa)
      - Pitch-shift if key change needed (librosa)
      - Apply effects per plan (pedalboard: reverb, compression, EQ, etc.)
      - Generate new parts (MusicGen with optional melody conditioning)
      - Mix all tracks with planned volume levels
  → Evaluation:
      - Objective: BPM accuracy, loudness, spectral balance, rhythmic density, stereo coherence
      - Subjective: LLM scores genre authenticity, musicality, production quality (1-10)
  → If score < threshold AND iteration < 3:
      - Feed evaluation feedback to planner
      - Planner outputs delta plan (only changes needed)
      - Re-execute changed parts only
      - Re-evaluate
  → Finalize: save all tracks + generate waveform peaks for DAW
```

## Backend API

| Method | Path | Purpose |
|--------|------|---------|
| POST | `/api/projects` | Upload MP3 + prompt |
| GET | `/api/projects/{id}` | Project metadata + status |
| POST | `/api/projects/{id}/remix` | Trigger remix pipeline |
| GET | `/api/projects/{id}/tracks` | List all tracks |
| GET | `/api/projects/{id}/tracks/{tid}/audio` | Stream track WAV |
| GET | `/api/projects/{id}/tracks/{tid}/waveform` | Pre-computed peaks JSON |
| PATCH | `/api/projects/{id}/tracks/{tid}` | Update mix params |
| POST | `/api/projects/{id}/mixdown` | Render final mix |
| WS | `/ws/{project_id}` | Real-time pipeline progress |

## Database Schema

- **Project**: id, name, prompt, status, original_filename, bpm, key, time_signature, current_iteration, created_at
- **Track**: id, project_id, name, type (stem/generated/processed), file_path, waveform_path, duration, volume_db, pan, mute, solo, iteration
- **Evaluation**: id, project_id, iteration, objective_scores (JSON), subjective_scores (JSON), feedback, passed
- **RemixPlan**: id, project_id, iteration, plan_json

## Key Design Decisions

- **Celery** (not ARQ): GPU-bound audio tasks need process isolation; Celery is battle-tested for this
- **Pre-computed waveform peaks**: ~10KB JSON per track for instant rendering vs decoding full WAV in browser
- **LLM for remix planning**: Genre transformation is creative; structured JSON output constrains LLM to executable parameters
- **Hybrid evaluation**: Objective catches technical issues (clipping, wrong BPM), LLM catches aesthetic issues (genre authenticity)
- **Zustand** (not Redux): Independent state slices (transport, mixer, project) with high-frequency updates (60fps faders)
- **WebSocket + Redis pub/sub**: Celery worker → Redis → FastAPI WS → browser for real-time progress

## Verification Milestones

1. **After Phase 1**: Upload MP3 → project created in DB → file stored
2. **After Phase 2**: Upload → see 4 stem waveforms → play/pause/mute stems in DAW
3. **After Phase 3**: Type remix description → watch progress → hear AI remix in DAW
4. **After Phase 4**: Tweak mixer settings → export final MP3
