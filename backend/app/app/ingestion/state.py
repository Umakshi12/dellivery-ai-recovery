from typing import TypedDict
from .contracts import ShipmentImportRow

class IngestionState(TypedDict, total=False):
    tenant_id: str
    rows: list[dict]
    accepted: list[dict]
    rejected: list[dict]
    duplicate_keys: list[str]
    errors: list[dict]
    source: str
