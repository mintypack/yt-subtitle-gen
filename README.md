# yt-subtitle-gen

Generate and translate YouTube subtitles on your own machine. Transcription runs
locally on your GPU with WhisperX; translation goes to an LLM provider of your
choosing. Results land in a browser editor where you can fix wording cue by cue
and export SRT, VTT or plain text.


<!-- video -->

[//]: # (![]&#40;https://files.catbox.moe/613pxu.mp4&#41;)

<iframe width="560" height="315" src="https://files.catbox.moe/613pxu.mp4" frameborder="0" allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture" allowfullscreen></iframe>

## What it does

- Paste a YouTube link and get back the video's metadata, its audio tracks and
  every caption track it publishes.
- Transcribe the audio with WhisperX, including word-level alignment, optional
  speaker diarization and optional vocal isolation for music-heavy sources.
- Or skip transcription entirely and reuse a caption track the uploader already
  published.
- Translate to any of the supported languages with an LLM, or reuse a published
  caption in the target language.
- Edit any cue in either language, then download the track you want.
- Every run is kept in a searchable history and can be re-run in place.

## Requirements

- **An NVIDIA GPU** with a current driver. The transcription stack is CUDA-only.
  CPU-only machines and Apple Silicon are not supported.
- **Docker** with the [NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html)
  installed, so the container can see the GPU.
- **About 5.7 GB of disk** for model weights, downloaded on first run into
  Docker-managed volumes. Alignment models are fetched per language, so the
  first video in a new source language adds to that.
- **An LLM provider.** Either an [OpenRouter](https://openrouter.ai) API key, or
  an [Ollama](https://ollama.com) instance you already run. Not needed if you
  only ever reuse published captions.

## Quickstart

```bash
git clone https://github.com/mintypack/yt-subtitle-gen.git
cd yt-subtitle-gen
docker compose up -d
```

That pulls prebuilt images from GitHub Container Registry. Open
<http://localhost:8080>, go to Settings, and enter your provider details. The
first request will be slow while the models download.

`latest` is used by default. To pin a version, set `SUBGEN_VERSION`:

```bash
SUBGEN_VERSION=0.1.0 docker compose up -d
```

To build from this checkout instead of pulling:

```bash
docker compose -f docker-compose.yml -f docker-compose.build.yml up -d --build
```

Passing `-f` turns off the automatic merge of `docker-compose.override.yml`, so
a machine that also uses one has to name all three files.

Only the web container publishes a port. Nginx serves the built frontend and
proxies `/api` to the backend on the internal network, with response buffering
turned off so job progress arrives live instead of at the end.

Application data lives in `backend/data/`: the SQLite database, downloaded audio
and generated files. Model weights live in the `hf-cache` and `torch-cache`
volumes. To point those at a cache your host already has, copy
`docker-compose.override.yml.example` to `docker-compose.override.yml`; compose
merges it automatically and the copy is gitignored.

## Configuration

Most settings are edited in the Settings screen and stored in the database, not
in the environment. Only these are read from the environment:

| Variable | Default | Purpose |
| --- | --- | --- |
| `SUBGEN_HOST` | `127.0.0.1` | Bind address. The Docker image sets `0.0.0.0`. |
| `SUBGEN_PORT` | `8000` | Backend port. |
| `SUBGEN_FRONTEND_ORIGIN` | `http://localhost:5173` | Origin allowed through CORS. Only matters for the Vite dev server. |
| `SUBGEN_DATA_DIR` | `backend/data` | Where the database, audio and output go. |
| `HF_TOKEN` | unset | Hugging Face token. Only needed for speaker diarization, which is off by default. |

No token is needed for a normal install. The ASR and alignment models are public,
and the voice-activity model ships inside the WhisperX package rather than being
downloaded. `HF_TOKEN` matters only if you turn speaker diarization on.


## Development

Two processes: the API on 8000 and the Vite dev server on 5173, which proxies
`/api` to the backend so the app stays same-origin.

```bash
# backend
cd backend
uv sync
uv run uvicorn app.main:app --reload

# frontend, in another shell
cd webui
pnpm install
pnpm dev
```

Native setup needs Python 3.13, `ffmpeg` and Node on your PATH. Node is not
optional: yt-dlp runs it to solve YouTube's player challenge.

Torch comes from the CUDA 12.8 wheel index, pinned in `pyproject.toml`. That is
what makes the stack work on Blackwell cards (RTX 50 series), which need `sm_120`
kernels that the default PyPI wheels do not carry.

Tests:

```bash
cd backend && uv run pytest
cd webui && pnpm test
```

## Releasing

Pushing a `v*.*.*` tag builds both images and publishes them to GHCR:

```bash
git tag v0.1.0
git push origin v0.1.0
```

`v0.1.0` publishes `0.1.0`, `0.1` and `latest` for each image. Tests are not run
in CI, so run them before tagging.

## API

Everything is under `/api`. JSON in and out, times in milliseconds, no auth.
Errors come back as `{"error": "<code>", "message": "<text>"}`.

| Method | Route | Purpose |
| --- | --- | --- |
| GET | `/health` | Liveness check. |
| POST | `/videos/inspect` | Probe a URL for metadata, audio streams, caption tracks, and whether it was processed before. Never touches the GPU. |
| POST | `/jobs` | Create and queue a job. |
| GET | `/jobs` | History, paginated. Filters: `status`, `lang`, `q`, `page`, `page_size`. |
| GET | `/jobs/{id}` | One job with all its cues. |
| GET | `/jobs/{id}/events` | SSE stream: `snapshot`, then `step` and `progress` deltas, closing on `done`, `failed` or `canceled`. |
| POST | `/jobs/{id}/cancel` | Stop a job. Queued stops now, running stops at the next step boundary. |
| POST | `/jobs/{id}/regenerate` | Run it again, replacing the previous result. |
| PATCH | `/jobs/{id}/cues/{index}` | Edit the text of one track on one cue. |
| DELETE | `/jobs/{id}` | Delete a job and its cues. |
| GET | `/jobs/{id}/download` | Render one track. Query: `track`, `format` (`srt`, `vtt`, `txt`). |
| GET | `/settings` | Current settings, without the API key. |
| PUT | `/settings` | Save settings. Omit the API key to keep the stored one. |
| POST | `/settings/test-connection` | Check the saved provider endpoint and credentials. |
| GET | `/models` | Model catalogue from the configured provider. |
| GET | `/languages` | Languages offered in the source and target pickers. |

A finished job carries one or two tracks, identified by where they came from:
`wh-<lang>` for Whisper, `yt-<lang>` for a reused YouTube caption, `llm-<lang>`
for a translation. Those ids are what `/download` expects.

FastAPI's generated docs are at <http://localhost:8000/docs>.

## Troubleshooting

**"No language detected" or the wrong source language.** YouTube only tags an
audio track's language when a video ships several of them. A single-track video
reports nothing, the audio stream shows up as `und`, and Whisper falls back to
detecting the language from the first 30 seconds, which is unreliable on a
music video or effects-heavy opening. Set the source language by hand in that case.

**A video with no captions at all.** Reusing a published caption is only offered
when one exists. Note that YouTube's auto-*translated* tracks are deliberately
ignored: they are machine translations of the ASR track, so an LLM translation of
the original is strictly better. Only genuinely uploaded subtitles and the one
real ASR track are listed.

**cuDNN or cuBLAS errors on startup.** The ASR backend needs shared libraries
that ship inside pip packages and are not on the loader search path. They are
opened explicitly at import time, in order, because `LD_LIBRARY_PATH` is only
read when a process starts and re-execing would kill the server. If you see
loader errors, check that `nvidia-cublas` and `nvidia-cudnn` installed correctly.
Note that only those two are loaded, not everything in the cuBLAS wheel: it also
ships a library that hijacks CPU BLAS calls and breaks numpy and torch.

**Models re-downloading, or permission errors in `~/.cache`.** Weights are kept
in named Docker volumes by default so a fresh machine needs no host layout. If
you use the override file to share your host cache instead, the container writes
into it as root, and a later native run may not be able to read it. Fix with
`chown -R $USER ~/.cache/huggingface ~/.cache/torch`.

**Speaker labels asking for a token.** Diarization uses pyannote models that are
gated on Hugging Face. Accept the model terms on their pages, then set `HF_TOKEN`
as described above.

## License

MIT. See [LICENSE](LICENSE).
