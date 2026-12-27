"""Approved deterministic customer messages; never generate delivery promises with an LLM."""
TEMPLATES = {
 "en": {"opt_out_ack":"You will no longer receive delivery recovery messages for this number.",
        "clarify":"I want to make sure I understood. Could you clarify what you would like us to do?",
        "action_confirmation":"I can help with that. Please confirm the details before I submit the request.",
        "human_handoff":"I am connecting you with our operations team."},
 "hi": {"opt_out_ack":"इस नंबर पर आपको डिलीवरी रिकवरी संदेश नहीं भेजे जाएंगे।",
        "clarify":"मैं सही समझना चाहता हूँ। कृपया बताएं कि आप क्या करवाना चाहते हैं।",
        "action_confirmation":"मैं मदद कर सकता हूँ। अनुरोध भेजने से पहले कृपया विवरण की पुष्टि करें।",
        "human_handoff":"मैं आपको हमारी ऑपरेशन्स टीम से जोड़ रहा हूँ।"},
 "hinglish": {"opt_out_ack":"Is number par aapko delivery recovery messages nahi bheje jayenge.",
        "clarify":"Main confirm karna chahta hoon ki maine sahi samjha. Aap kya karwana chahte hain?",
        "action_confirmation":"Main help kar sakta hoon. Request bhejne se pehle details confirm kar dein.",
        "human_handoff":"Main aapko operations team se connect kar raha hoon."},
 "ta": {"opt_out_ack":"இந்த எண்ணிற்கு இனி டெலிவரி தொடர்பான மீட்பு செய்திகள் அனுப்பப்படாது.",
       "clarify":"நான் சரியாகப் புரிந்துகொள்ள, நீங்கள் என்ன செய்ய விரும்புகிறீர்கள் என்பதைத் தெளிவுபடுத்த முடியுமா?",
       "action_confirmation":"கோரிக்கையை அனுப்புவதற்கு முன் விவரங்களை உறுதிப்படுத்தவும்.",
       "human_handoff":"உங்களை எங்கள் செயல்பாட்டுக் குழுவுடன் இணைக்கிறேன்."}
}
def render_template(template_id: str, language: str = "en") -> str:
    language = language if language in TEMPLATES else "en"
    try:
        return TEMPLATES[language][template_id]
    except KeyError as exc:
        raise ValueError(f"Unknown approved message template: {template_id}") from exc
