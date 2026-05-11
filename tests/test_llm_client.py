import pytest
from unittest.mock import MagicMock, patch
from task_automation.config import Config
from task_automation.llm_client import LLMClient


def _config(provider="anthropic"):
    return Config(llm_provider=provider, model_name="claude-sonnet-4-6", api_key="test")


def test_none_provider_raises():
    client = LLMClient(_config("none"))
    with pytest.raises(NotImplementedError):
        client.complete("sys", "user")


def test_complete_calls_underlying_client():
    config = _config("anthropic")
    client = LLMClient(config)
    mock_response = MagicMock()
    mock_response.content = "hello"
    mock_lc = MagicMock()
    mock_lc.invoke.return_value = mock_response
    client._client = mock_lc

    result = client.complete("system prompt", "user prompt")

    assert result == "hello"
    mock_lc.invoke.assert_called_once()
    args = mock_lc.invoke.call_args[0][0]
    assert any("system prompt" in str(m.content) for m in args)
    assert any("user prompt" in str(m.content) for m in args)


def test_prompt_logged_to_db():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from task_automation.database import Base, PromptLog

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()

    config = _config("anthropic")
    client = LLMClient(config, db_session=session)
    mock_response = MagicMock()
    mock_response.content = "response text"
    mock_lc = MagicMock()
    mock_lc.invoke.return_value = mock_response
    client._client = mock_lc

    client.complete("sys", "usr")

    logs = session.query(PromptLog).all()
    assert len(logs) == 1
    assert logs[0].system_prompt == "sys"
    assert logs[0].user_prompt == "usr"
    assert logs[0].response == "response text"
