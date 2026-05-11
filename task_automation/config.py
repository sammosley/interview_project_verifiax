from __future__ import annotations

from pathlib import Path
from typing import Literal

import yaml
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Config(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore",
        populate_by_name=True,
    )

    llm_provider: Literal["anthropic", "openai", "ollama", "none"] = "anthropic"
    model_name: str = "claude-sonnet-4-6"
    api_key: str = Field(default="", validation_alias="ANTHROPIC_API_KEY")
    temperature: float = 0.2
    ollama_base_url: str = "http://localhost:11434"
    database_path: str = "automation.db"
    use_llm_for_testplan: bool = True
    use_llm_for_code: bool = True
    use_llm_for_tests: bool = True

    @classmethod
    def from_yaml(cls, path: str = "config.yaml") -> "Config":
        data: dict = {}
        p = Path(path)
        if p.exists():
            with open(p) as f:
                data = yaml.safe_load(f) or {}
        return cls(**data)
