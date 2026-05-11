from __future__ import annotations

import time
from typing import TYPE_CHECKING

from task_automation.config import Config

if TYPE_CHECKING:
    from sqlalchemy.orm import Session


class LLMClient:
    def __init__(self, config: Config, db_session: "Session | None" = None):
        self._config = config
        self._db_session = db_session
        self._client = self._build_client()

    def _build_client(self):
        if self._config.llm_provider == "anthropic":
            from langchain_anthropic import ChatAnthropic
            import os
            key = self._config.api_key or os.environ.get("ANTHROPIC_API_KEY", "")
            return ChatAnthropic(
                model=self._config.model_name,
                temperature=self._config.temperature,
                api_key=key,
            )
        elif self._config.llm_provider == "openai":
            from langchain_openai import ChatOpenAI
            import os
            key = self._config.api_key or os.environ.get("OPENAI_API_KEY", "")
            return ChatOpenAI(
                model=self._config.model_name,
                temperature=self._config.temperature,
                api_key=key,
            )
        elif self._config.llm_provider == "ollama":
            from langchain_ollama import ChatOllama
            return ChatOllama(
                model=self._config.model_name,
                temperature=self._config.temperature,
                base_url=self._config.ollama_base_url,
            )
        return None

    def complete(self, system_prompt: str, user_prompt: str) -> str:
        if self._config.llm_provider == "none" or self._client is None:
            raise NotImplementedError("LLM provider is set to 'none'")

        from langchain_core.messages import HumanMessage, SystemMessage

        start = time.time()
        messages = [SystemMessage(content=system_prompt), HumanMessage(content=user_prompt)]
        response = self._client.invoke(messages)
        latency = time.time() - start
        raw = response.content if hasattr(response, "content") else str(response)

        self._log(system_prompt, user_prompt, str(raw), latency)
        return str(raw)

    def _log(self, system_prompt: str, user_prompt: str, response: str, latency: float) -> None:
        if self._db_session is None:
            return
        try:
            from task_automation.database import PromptLog
            from datetime import datetime, timezone
            log = PromptLog(
                model=self._config.model_name,
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                response=response,
                latency_seconds=latency,
                created_at=datetime.now(timezone.utc),
            )
            self._db_session.add(log)
            self._db_session.commit()
        except Exception:
            pass
