# syntax=docker/dockerfile:1

FROM python:3.13-slim-bookworm

# ffmpeg is used by yt-dlp and demucs; git covers any dependency that resolves
# to a source checkout rather than a wheel. nodejs runs YouTube's player script:
# without a JS runtime the media URLs of some videos cannot be deciphered and
# their download fails with a 403, while metadata extraction still works.
RUN apt-get update && apt-get install -y --no-install-recommends \
      ffmpeg \
      git \
      nodejs \
      ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Matches the uv that wrote uv.lock, so --frozen reads the same lockfile format.
COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /uvx /bin/

WORKDIR /app

# The NVIDIA container runtime mounts the host driver in on these two variables.
# An nvidia/cuda base image would set them; on a plain base they have to be
# declared. The CUDA runtime itself comes from torch's cu128 wheels, not the
# image, which keeps the pinned sm_120 build the single source of truth.
ENV NVIDIA_VISIBLE_DEVICES=all \
    NVIDIA_DRIVER_CAPABILITIES=compute,utility

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/app/.venv \
    PATH="/app/.venv/bin:$PATH"

# Dependencies install in their own layer so editing application code does not
# trigger a multi-gigabyte torch reinstall.
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev

COPY app ./app

# Loopback is right for a host process and unreachable inside a container.
ENV SUBGEN_HOST=0.0.0.0 \
    SUBGEN_PORT=8000

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
