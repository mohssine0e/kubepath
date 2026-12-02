"""Suggest a lesson concept and practical transfer task for a review item."""

import re
from typing import Any


_STOP_WORDS = {
    "about", "after", "again", "from", "have", "into", "only", "should",
    "their", "there", "these", "this", "using", "what", "when", "where",
    "which", "with", "would", "your", "does", "that", "then", "them",
    "command", "kubectl", "kubernetes", "resource", "resources", "chapter",
}


def _terms(value: str) -> set[str]:
    return {word for word in re.findall(r"[a-z][a-z0-9]+", value.lower())
            if len(word) >= 3 and word not in _STOP_WORDS}


def suggest_review_links(chapter: dict[str, Any], question: dict[str, Any]) -> tuple[int, dict[str, Any] | None]:
    """Return a 1-based related concept position and an optional scenario.

    Suggestions help navigation; authors can add ``review_concept`` and
    ``review_scenario`` to a question when an exact mapping is needed.
    """
    concepts = chapter.get("concepts", [])
    scenarios = chapter.get("scenarios", [])
    target = _terms(question.get("question", "") + " " + question.get("explanation", ""))
    authored_concept = question.get("review_concept")
    if type(authored_concept) is int and 1 <= authored_concept <= len(concepts):
        concept_index = authored_concept
    else:
        def concept_score(concept: dict[str, Any]) -> int:
            title = _terms(concept.get("title", ""))
            key_points = _terms(" ".join(concept.get("key_points", [])))
            return 3 * len(target & title) + len(target & key_points)
        ranked = max(range(1, len(concepts) + 1),
                     key=lambda index: concept_score(concepts[index - 1]), default=0)
        concept_index = ranked if ranked and concept_score(concepts[ranked - 1]) else 0
    authored_scenario = question.get("review_scenario")
    scenario = next((item for item in scenarios if item.get("id") == authored_scenario), None)
    if scenario is None and scenarios:
        def scenario_score(item: dict[str, Any]) -> int:
            return (
            3 * len(target & _terms(item.get("title", "")))
            + len(target & _terms(item.get("description", "")))
            )
        ranked = max(scenarios, key=scenario_score)
        scenario = ranked if scenario_score(ranked) else None
    return concept_index, scenario
