from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_MODEL = "claude-sonnet-5-5"


class Settings(BaseSettings):
    """Runtime configuration, read from FIELDWISE_* environment variables.

    The Anthropic API key is read by the Anthropic SDK itself (ANTHROPIC_API_KEY).
    """

    model_config = SettingsConfigDict(env_prefix="FIELDWISE_")

    data_dir: Path = Path("data")
    model: str = DEFAULT_MODEL
    max_files_per_run: int = 1  # raised to 20 in ticket 05
    max_file_bytes: int = 25 * 1024 * 1024

    @property
    def database_path(self) -> Path:
        return self.data_dir / "fieldwise.db"

    @property
    def uploads_dir(self) -> Path:
        return self.data_dir / "uploads"
