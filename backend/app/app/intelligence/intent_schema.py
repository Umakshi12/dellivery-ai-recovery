from typing import Literal
from pydantic import BaseModel, Field

class IntentClassification(BaseModel):
    intent: Literal["reattempt", "address_update", "prepaid", "rto", "delivery_status",
                    "customer_complaint", "human_handoff", "opt_out", "affirm", "deny", "unknown"]
    confidence: float = Field(ge=0, le=1)
    language: Literal["en", "hi", "hinglish", "ta", "unknown"] = "unknown"
    entities: dict[str, str] = Field(default_factory=dict)
    requires_clarification: bool = False
    rationale_code: str = Field(description="Short non-sensitive reason code; never include chain-of-thought.")
