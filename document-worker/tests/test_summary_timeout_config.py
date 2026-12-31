import pytest

from worker import WorkerConfig


def configure(monkeypatch, provider, stale):
    for key, value in {"POSTGRES_DB": "demo", "POSTGRES_USER": "demo",
                       "POSTGRES_PASSWORD": "fictitious-password",
                       "AI_PROVIDER": provider, "AI_SUMMARY_STALE_AFTER_SECONDS": str(stale)}.items():
        monkeypatch.setenv(key, value)


@pytest.mark.parametrize("stale", [600, 1200, 1799])
def test_external_worker_refuses_premature_job_recovery(monkeypatch, stale):
    configure(monkeypatch, "anthropic", stale)
    with pytest.raises(ValueError, match="at least 1800"):
        WorkerConfig.from_environment()


def test_default_budget_and_recovery_margin(monkeypatch):
    configure(monkeypatch, "anthropic", 1800)
    monkeypatch.delenv("AI_SUMMARY_MAX_TOKENS", raising=False)
    config = WorkerConfig.from_environment()
    assert config.ai_summary_max_tokens == 32000
    assert config.ai_summary_stale_after_seconds == 1800


def test_local_mock_does_not_need_an_external_request_deadline(monkeypatch):
    configure(monkeypatch, "mock", 10)
    assert WorkerConfig.from_environment().ai_summary_stale_after_seconds == 10
