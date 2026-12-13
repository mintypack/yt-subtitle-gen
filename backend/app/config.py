"""
App settings read from the environment.
"""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Runtime paths and secrets. Env vars use the SUBGEN_ prefix."""

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_prefix="SUBGEN_",
        extra="ignore",
    )

    # The app is local and single user, so it stays on the loopback interface.
    host: str = "127.0.0.1"
    port: int = 8000

    # Vite dev server, allowed through CORS.
    frontend_origin: str = "http://localhost:5173"

    data_dir: Path = BACKEND_DIR / "data"

    # Token for pyannote diarization models, read without the SUBGEN_ prefix.
    hf_token: str | None = None

    @property
    def db_path(self) -> Path:
        return self.data_dir / "subgen.db"

    @property
    def audio_dir(self) -> Path:
        return self.data_dir / "audio"

    @property
    def video_dir(self) -> Path:
        return self.data_dir / "video"

    @property
    def output_dir(self) -> Path:
        return self.data_dir / "output"

    def make_dirs(self) -> None:
        """Create the data directories if they are missing."""
        for path in (self.data_dir, self.audio_dir, self.video_dir, self.output_dir):
            path.mkdir(parents=True, exist_ok=True)


settings = Settings()
