from app.pii import mask_pii, contains_pii


def test_masks_email_phone_pin_and_government_id():
    text = "Call 9876543210 or mail kavya@example.com, PIN 560038, Aadhaar 1234 5678 9012"
    masked = mask_pii(text)
    assert "9876543210" not in masked
    assert "kavya@example.com" not in masked
    assert "560038" not in masked
    assert "1234 5678 9012" not in masked
    assert contains_pii(text)


def test_address_message_is_removed_from_model_context():
    assert mask_pii("Flat 302 Shanti Apartments near SBI ATM") == "[ADDRESS_DETAILS_REDACTED]"


def test_non_pii_intent_text_is_preserved():
    text = "Main parso subah ghar par rahunga"
    assert mask_pii(text) == text


def test_masks_explicitly_declared_name():
    assert "Kavya Sharma" not in mask_pii("My name is Kavya Sharma and I need help")
