import logging

from langgraph.graph import END, START, StateGraph

from app.agents.nodes.audit import audit_node
from app.agents.nodes.candidate_retrieval import candidate_retrieval_node
from app.agents.nodes.image_analysis import image_analysis_node
from app.agents.nodes.intake import intake_node
from app.agents.nodes.match_evaluation import match_evaluation_node
from app.agents.nodes.notification import notification_node
from app.agents.nodes.text_analysis import text_analysis_node
from app.agents.state import ReportWorkflowState

logger = logging.getLogger(__name__)


def _route_after_intake(state: ReportWorkflowState) -> str:
    if state.get("fatal_error"):
        return "audit"
    if state.get("has_images"):
        return "image_analysis"
    return "text_analysis"


def _route_after_text(state: ReportWorkflowState) -> str:
    if state.get("fatal_error"):
        return "audit"
    return "candidate_retrieval"


def build_report_matching_graph():
    builder = StateGraph(ReportWorkflowState)
    builder.add_node("intake", intake_node)
    builder.add_node("image_analysis", image_analysis_node)
    builder.add_node("text_analysis", text_analysis_node)
    builder.add_node("candidate_retrieval", candidate_retrieval_node)
    builder.add_node("match_evaluation", match_evaluation_node)
    builder.add_node("notification", notification_node)
    builder.add_node("audit", audit_node)

    builder.add_edge(START, "intake")
    builder.add_conditional_edges(
        "intake",
        _route_after_intake,
        {
            "image_analysis": "image_analysis",
            "text_analysis": "text_analysis",
            "audit": "audit",
        },
    )
    builder.add_edge("image_analysis", "text_analysis")
    builder.add_conditional_edges(
        "text_analysis",
        _route_after_text,
        {
            "candidate_retrieval": "candidate_retrieval",
            "audit": "audit",
        },
    )
    builder.add_edge("candidate_retrieval", "match_evaluation")
    builder.add_edge("match_evaluation", "notification")
    builder.add_edge("notification", "audit")
    builder.add_edge("audit", END)
    return builder.compile()


_COMPILED_GRAPH = None


def get_report_matching_graph():
    global _COMPILED_GRAPH
    if _COMPILED_GRAPH is None:
        _COMPILED_GRAPH = build_report_matching_graph()
    return _COMPILED_GRAPH


def run_report_workflow(report_id: str, workflow_id: str) -> ReportWorkflowState:
    initial_state: ReportWorkflowState = {
        "report_id": report_id,
        "workflow_id": workflow_id,
        "errors": [],
    }
    try:
        graph = get_report_matching_graph()
        return graph.invoke(initial_state)
    except Exception as exc:
        logger.exception(
            "LangGraph execution failed; executing deterministic service fallback",
            extra={"extra_data": {"workflow_id": workflow_id, "error": str(exc)}},
        )
        state = intake_node(initial_state)
        if not state.get("fatal_error"):
            if state.get("has_images"):
                state = image_analysis_node(state)
            state = text_analysis_node(state)
            if not state.get("fatal_error"):
                state = candidate_retrieval_node(state)
                state = match_evaluation_node(state)
                state = notification_node(state)
        return audit_node(state)
