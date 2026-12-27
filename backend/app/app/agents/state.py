from typing import Annotated, TypedDict
from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages

class RecoveryState(TypedDict, total=False):
    tenant_id: str
    customer_id: str
    shipment_id: str
    conversation_id: str
    thread_id: str
    messages: Annotated[list[AnyMessage], add_messages]
    intent: str
    intent_confidence: float
    language: str
    entities: dict[str, str]
    customer_data: dict[str, str]
    pending_action: str | None
    validation_errors: list[str]
    requires_clarification: bool
    action_authorized: bool
    response_template_id: str | None
    handoff_required: bool
