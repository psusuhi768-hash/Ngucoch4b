"""Fail-closed invalidation of derived AI and export artifacts."""
from __future__ import annotations

def invalidate_ai_artifacts(state: dict, *, keep_order: bool = False) -> None:
    state["niche_ai_result"] = None
    state["niche_evidence"] = None
    if not keep_order:
        state["niche_order_data"] = None
        state["niche_selected_order"] = None
    state["niche_export_artifact"] = None
    for key in list(state.keys()):
        if str(key).startswith("niche_action_draft_"):
            state.pop(key, None)
    state.pop("niche_show_draft_preview", None)
    state["niche_has_unsaved_draft"] = False
