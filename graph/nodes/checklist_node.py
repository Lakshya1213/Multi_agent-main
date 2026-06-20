from agents.checklist_agent import checklist_agent, question_for_checklist_item


def checklist_node(state):
    """
    This node updates checklist for the active stage.

    It reads:
    - active_stage
    - transcript
    - checklist_status_by_stage

    It writes:
    - checklist
    - checklist_status_by_stage
    - next_best_question
    - stage_completed
    """

    active_stage = state.get("active_stage")
    transcript = state.get("transcript")

    checklist_status_by_stage = state.get("checklist_status_by_stage", {})
    asked_items_by_stage = state.get("asked_checklist_items_by_stage", {})

    current_stage_status = checklist_status_by_stage.get(active_stage, {})

    checklist_result = checklist_agent(
        stage=active_stage,
        transcript=transcript,
        current_status=current_stage_status,
        speaker=state.get("speaker")
    )

    state["checklist"] = checklist_result

    checklist_status_by_stage[active_stage] = checklist_result.get(
        "final_status",
        checklist_result.get("updated_status", current_stage_status)
    )

    state["checklist_status_by_stage"] = checklist_status_by_stage

    missing_items = checklist_result.get("missing_items", [])
    asked_items = asked_items_by_stage.get(active_stage, [])
    covered_items = set(checklist_result.get("covered_items", []))
    asked_items = [item for item in asked_items if item not in covered_items]

    next_item = None
    for item in missing_items:
        if item not in asked_items:
            next_item = item
            break

    if next_item is None and missing_items:
        next_item = missing_items[0]
        asked_items = []

    if next_item:
        next_question = question_for_checklist_item(active_stage, next_item)
        checklist_result["next_best_question"] = next_question
        checklist_result["next_best_item"] = next_item
        if next_item not in asked_items:
            asked_items.append(next_item)
    else:
        next_question = checklist_result.get("next_best_question")
        checklist_result["next_best_item"] = None

    asked_items_by_stage[active_stage] = asked_items
    state["asked_checklist_items_by_stage"] = asked_items_by_stage
    state["next_best_question"] = next_question

    completion_percent = checklist_result.get("completion_percent", 0)
    state["stage_completed"] = completion_percent == 100

    return state
