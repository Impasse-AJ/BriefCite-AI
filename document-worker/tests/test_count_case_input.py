from uuid import uuid4

import pytest

from ai_summary import SectionCatalog
from evals.count_case_input import ROOT, count_export


class CountOnlyProvider:
    model = "claude-opus-5-5"
    effort = "high"
    max_tokens = 32000

    def __init__(self):
        self.calls = 0

    def count_tokens(self, sources, catalog, matter):
        self.calls += 1
        assert len(sources) == 10
        assert matter == "BANK_FRAUD"
        return 40000


def export():
    case_id = str(uuid4())
    return {"caseId": case_id, "isDemo": True, "payload": {
        "case": {"id": case_id, "reference": "BC-DEMO-006", "matter": "BANK_FRAUD"},
        "client": {"id": str(uuid4()), "firstName": "Cliente ficticio"},
        "documents": [{"id": str(uuid4()), "filename": f"DOC-{n:02d}_demo.pdf", "pages": []}
                      for n in range(1, 9)],
    }}


def test_one_count_only_request_returns_usage_and_cost_without_any_source_text():
    provider = CountOnlyProvider()
    result = count_export(export(), SectionCatalog.load(ROOT / "summary-sections.json"), provider)
    assert provider.calls == 1
    assert result["inputTokens"] == 40000
    assert result["maximumGenerationCostUsd"] == 0.8
    assert result["networkOperation"] == "messages/count_tokens"
    assert result["generationCalls"] == result["databaseConnections"] == 0
    assert result["countingCostUsd"] == 0
    assert "payload" not in result and "sources" not in result and "text" not in result


@pytest.mark.parametrize("change", ("real", "different_case", "wrong_id", "extra_document"))
def test_invalid_export_is_rejected_before_any_network_call(change):
    data = export()
    if change == "real":
        data["isDemo"] = False
    elif change == "different_case":
        data["payload"]["case"]["reference"] = "BC-2024-001"
    elif change == "wrong_id":
        data["caseId"] = str(uuid4())
    else:
        data["payload"]["documents"].append({"id": str(uuid4()), "filename": "DOC-09_demo.pdf"})
    provider = CountOnlyProvider()
    with pytest.raises(ValueError):
        count_export(data, SectionCatalog.load(ROOT / "summary-sections.json"), provider)
    assert provider.calls == 0
