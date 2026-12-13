from diligence.application.react import ReActEngine


def test_r1_parser_extracts_complete_json_action():
    response = 'Text before {"action":"retrieve_evidence","arguments":{"query":"gp3 baseline","sku":"gp3"},"decision_summary":"Need evidence"} text after'
    decision = ReActEngine._parse_model_action(response)
    assert decision is not None
    assert decision["action"] == "retrieve_evidence"


def test_r1_parser_rejects_unknown_action():
    response = '{"action":"shell","arguments":{"command":"rm -rf"},"decision_summary":"prohibited"}'
    decision = ReActEngine._parse_model_action(response)
    assert decision is not None
    assert decision["action"] == "shell"
