from langgraph.graph import END, START, StateGraph
from .state import IngestionState

def normalize_rows(state: IngestionState) -> dict:
    normalized = []
    for row in state.get("rows", []):
        normalized.append({str(k).strip().lower(): (v.strip() if isinstance(v, str) else v)
                           for k, v in row.items()})
    return {"rows": normalized, "accepted": [], "rejected": [], "errors": []}

def validate_rows(state: IngestionState) -> dict:
    from .contracts import ShipmentImportRow
    accepted, rejected, errors = [], [], []
    for index, row in enumerate(state.get("rows", []), start=1):
        try:
            accepted.append(ShipmentImportRow.model_validate(row).model_dump())
        except Exception as exc:
            rejected.append(row)
            errors.append({"row": index, "error": type(exc).__name__})
    return {"accepted": accepted, "rejected": rejected, "errors": errors}

def route_after_validation(state: IngestionState) -> str:
    return "complete" if not state.get("accepted") else "complete"

def build_ingestion_graph(checkpointer=None):
    """Deterministic LangGraph pipeline for normalization and schema/quarantine routing."""
    graph = StateGraph(IngestionState)
    graph.add_node("normalize", normalize_rows)
    graph.add_node("validate_and_quarantine", validate_rows)
    graph.add_edge(START, "normalize")
    graph.add_edge("normalize", "validate_and_quarantine")
    graph.add_conditional_edges("validate_and_quarantine", route_after_validation,
                                {"complete": END})
    return graph.compile(checkpointer=checkpointer)
