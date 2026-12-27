from langchain_core.messages import HumanMessage
from ..intelligence.intent_classifier import IntentClassifier
from .state import RecoveryState

def make_classify_node(classifier: IntentClassifier):
    async def classify_intent(state: RecoveryState) -> dict:
        messages = state.get("messages", [])
        latest = next((m for m in reversed(messages) if isinstance(m, HumanMessage)), None)
        if latest is None:
            return {"intent": "unknown", "intent_confidence": 0.0, "requires_clarification": True}
        context = "\n".join(f"{m.type}: {m.content}" for m in messages[-12:-1])
        result = await classifier.classify(str(latest.content), context)
        return {"intent": result.intent, "intent_confidence": result.confidence,
                "language": result.language, "entities": result.entities,
                "requires_clarification": result.requires_clarification}
    return classify_intent

async def policy_gate(state: RecoveryState) -> dict:
    """Deterministic policy gate. LLM output is data, never authorization."""
    intent = state.get("intent", "unknown")
    if intent == "opt_out":
        return {"action_authorized": False, "handoff_required": False, "response_template_id": "opt_out_ack"}
    if intent in {"unknown", "human_handoff"} or state.get("requires_clarification"):
        return {"action_authorized": False, "handoff_required": intent == "human_handoff",
                "response_template_id": "clarify"}
    return {"action_authorized": False, "handoff_required": False, "pending_action": intent,
            "response_template_id": "action_confirmation"}
