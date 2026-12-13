from diligence.application.model_react import parse_model_action


def test_parser_extracts_json_object_embedded_in_text():
    response = 'Text before {"action":"retrieve_evidence","arguments":{"query":"gp3 baseline","sku":"gp3"},"decision_summary":"Need evidence"} text after'
    decision = parse_model_action(response)
    assert decision["action"] == "retrieve_evidence"
    assert decision["arguments"]["sku"] == "gp3"


def test_parser_strips_think_blocks():
    response = '<think>{"action":"finish","arguments":{}}</think>{"action":"escalate","arguments":{"reason":"r"}}'
    assert parse_model_action(response)["action"] == "escalate"


def test_parser_passes_unknown_action_through_for_the_loop_to_block():
    """The parser is syntactic; the loop records non-permitted actions as unauthorized attempts."""
    decision = parse_model_action('{"action":"shell","arguments":{"command":"rm -rf"},"decision_summary":"prohibited"}')
    assert decision["action"] == "shell"


def test_parser_rejects_non_object_arguments_and_non_json():
    assert parse_model_action('{"action":"finish","arguments":"done"}') is None
    assert parse_model_action("I will retrieve evidence next.") is None
    assert parse_model_action("") is None


def test_parser_defaults_missing_summary():
    decision = parse_model_action('{"action":"escalate","arguments":{"reason":"r"}}')
    assert decision["decision_summary"] == "No summary supplied"
