from enum import StrEnum
from pathlib import Path

from pydantic import AliasChoices, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class ModelProvider(StrEnum):
    ANTHROPIC = "anthropic"
    OPENROUTER = "openrouter"  # ADR 0018


DEFAULT_MODELS = {
    ModelProvider.ANTHROPIC: "claude-sonnet-5-5",
    ModelProvider.OPENROUTER: "qwen/qwen3.8-27b",
}


class Settings(BaseSettings):
    """Runtime configuration, read from FIELDWISE_* environment variables.

    The Anthropic API key is read by the Anthropic SDK itself (ANTHROPIC_API_KEY);
    the OpenRouter key from OPENROUTER_API_KEY.
    """

    model_config = SettingsConfigDict(env_prefix="FIELDWISE_")

    data_dir: Path = Path("data")
    model_provider: ModelProvider = ModelProvider.ANTHROPIC
    model: str | None = None  # default depends on the provider
    openrouter_api_key: SecretStr | None = Field(
        default=None, validation_alias=AliasChoices("OPENROUTER_API_KEY")
    )
    max_image_pages: int = 30  # page limit when pages are sent as images (ADR 0018)
    # OpenRouter `reasoning.effort`: "none" turns thinking off (cheaper, faster); empty
    # leaves the model's default. Models whose reasoning is mandatory need it empty.
    openrouter_reasoning_effort: str = "none"
    # MLflow tracing (ADR 0012, 0023): on when a tracking URI is set, e.g. http://mlflow:5000.
    mlflow_tracking_uri: str | None = None
    mlflow_experiment: str = "fieldwise"
    # Demo mode (ADR 0013, 0025): replays recorded runs of sample PDFs; uploads are refused
    # and no model is called, so no key is needed.
    demo: bool = False
    demo_dir: Path = Path("demo")
    demo_run_max_age_hours: float = 24
    demo_max_runs: int = 100
    max_files_per_run: int = 20
    max_file_bytes: int = 25 * 1024 * 1024

    @property
    def resolved_model(self) -> str:
        return self.model or DEFAULT_MODELS[self.model_provider]

    @property
    def database_path(self) -> Path:
        return self.data_dir / "fieldwise.db"

    @property
    def uploads_dir(self) -> Path:
        return self.data_dir / "uploads"

    @property
    def exports_dir(self) -> Path:
        return self.data_dir / "exports"
