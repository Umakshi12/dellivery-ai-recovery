from langgraph.graph import END, START, StateGraph
from .nodes import make_classify_node, policy_gate
from .state import RecoveryState
from ..intelligence.intent_classifier import IntentClassifier

def build_recovery_graph(classifier: IntentClassifier, checkpointer=None):
    """Build the graph. Inject a durable PostgreSQL checkpointer outside unit tests."""
    graph = StateGraph(RecoveryState)
    graph.add_node("classify_intent", make_classify_node(classifier))
    graph.add_node("policy_gate", policy_gate)
    graph.add_edge(START, "classify_intent")
    graph.add_edge("classify_intent", "policy_gate")
    graph.add_edge("policy_gate", END)
    return graph.compile(checkpointer=checkpointer)
