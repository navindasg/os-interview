# os-int — local voice interview bot

A fully on-device mock-interview app built on top of [osvoice](https://github.com/navindasg/osvoice).
Upload a resume and a job description, press **Start**, and have a real-time voice
interview with a local model that asks tailored questions, can pull a coding
problem, and ends the call — then a larger local model grades you.

```
resume (PDF/DOCX) + job description + notes
        │
        ▼  POST /start
  gemma4:26b-mlx  ──►  in-depth interview questions
        │
        ▼  /ws (voice)
  parakeet STT ─► gemma4:e4b-mlx ─► kokoro TTS     (osvoice pipeline)
        │            │  tools: fetch_coding_problem, end_call
        │            └─ deterministic context compaction each turn
        ▼  call ends
  gemma4:26b-mlx  ──►  grade + per-dimension notes
```

## How it works

- **Vendored osvoice** (`osvoice/`) — the voice pipeline (STT → LLM → TTS over a
  WebSocket), lightly and generically extended so a model can call tools and end
  a call (`PipelineEvent.data`, a `?session=` factory, `ToolCallingPipeline` with
  a sentinel parser, and a `call_ended` lifecycle). These edits are interview-agnostic.
- **Interview layer** (`osint/`) — resume/JD ingestion, heavy-model question
  generation, the `InterviewPipeline` (rebuilds its system prompt from structured
  state each turn = deterministic compaction), tools (end call, fetch coding
  problem via keyless `ddgs`), heavy-model grading, and the FastAPI server + UI.

The live model only ever sees a tiny raw history window; everything durable
(instructions, which questions were asked, the next question) is projected into a
freshly-built system prompt every turn, so context stays bounded deterministically.

## Prerequisites

- Apple Silicon Mac (osvoice uses MLX for STT/TTS).
- [Ollama](https://ollama.com) running, with both models pulled:
  ```bash
  OLLAMA_KEEP_ALIVE=-1 ollama serve            # in one shell
  ollama pull gemma4:e4b-mlx                    # live interviewer (small/fast)
  ollama pull gemma4:26b-mlx                    # question-gen + grading (heavy)
  ```
- A microphone (granted to your browser).

## Install & run

```bash
python3.12 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

osint doctor      # checks Ollama + that both models are present
osint serve       # serves http://127.0.0.1:9754
open http://127.0.0.1:9754
```

Then: choose a resume, paste the job description (+ optional notes), **Start
interview**, hold **Talk** (or space) to answer, and **End interview** (or let the
interviewer wrap up) to get your grade.

## Configuration

All knobs are environment variables (see `osint/config.py`). Common ones:

| Var | Default | Meaning |
|-----|---------|---------|
| `OSINT_LIVE_MODEL` | `gemma4:e4b-mlx` | live voice interviewer model |
| `OSINT_HEAVY_MODEL` | `gemma4:26b-mlx` | question-gen + grading model |
| `OSINT_QUESTION_COUNT` | `8` | questions to generate |
| `OSINT_HISTORY_TURNS` | `2` | raw history window (state carries the rest) |
| `OSINT_SEARCH_BACKEND` | `ddgs` | coding-problem search: `ddgs` \| `bank` |
| `OSINT_PORT` | `9754` | server port |

## Testing

The deterministic core (state, compaction, prompt building, tools, ingestion,
schemas, the sentinel parser, and a full fake-provider interview run) needs no
hardware or Ollama:

```bash
pytest -q                       # ~100 tests, no MLX/Ollama required
pytest --cov=osint --cov-report=term-missing
```
