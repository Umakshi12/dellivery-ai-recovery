import pytest
from app.validation.customer_data import normalize_indian_phone, validate_customer_name, validate_indian_pincode_format
from app.messaging.templates import render_template
from app.agents.nodes import policy_gate

def test_indian_phone_normalization():
    assert normalize_indian_phone("9876543210") == "+919876543210"

def test_invalid_indian_phone_rejected():
    with pytest.raises(Exception):
        normalize_indian_phone("12345")

def test_pincode_format_is_six_digits_only():
    assert validate_indian_pincode_format("560038") == "560038"
    with pytest.raises(ValueError):
        validate_indian_pincode_format("56003")

def test_customer_name_validation():
    assert validate_customer_name("  Asha   Sharma ") == "Asha Sharma"
    with pytest.raises(ValueError):
        validate_customer_name("Asha123")

def test_predefined_templates_are_selected_not_generated():
    assert "no longer receive" in render_template("opt_out_ack", "en")

@pytest.mark.asyncio
async def test_llm_classification_never_authorizes_action():
    result = await policy_gate({"intent": "reattempt", "requires_clarification": False})
    assert result["action_authorized"] is False
    assert result["response_template_id"] == "action_confirmation"
