"""Review items should point to an actual lesson and practical task."""

from kubepath.content.review_links import suggest_review_links


def test_review_links_use_authored_targets_when_present():
    chapter = {
        "concepts": [{"title": "A"}, {"title": "B"}],
        "scenarios": [{"id": "scenario-01", "title": "A"},
                      {"id": "scenario-02", "title": "B"}],
    }
    question = {"question": "A", "review_concept": 2, "review_scenario": "scenario-02"}
    assert suggest_review_links(chapter, question) == (2, chapter["scenarios"][1])


def test_review_links_match_words_in_concept_and_scenario():
    chapter = {
        "concepts": [{"title": "Pod Networking", "key_points": []},
                     {"title": "ConfigMap Environment", "key_points": ["envFrom loads keys"]}],
        "scenarios": [{"id": "scenario-01", "title": "Network Policy"},
                      {"id": "scenario-02", "title": "ConfigMap Environment Repair"}],
    }
    question = {"question": "Why does a ConfigMap environment variable stay old?",
                "explanation": "Pod environment variables need a restart."}
    assert suggest_review_links(chapter, question) == (2, chapter["scenarios"][1])


def test_review_links_omit_unrelated_suggestions():
    chapter = {"concepts": [{"title": "Secrets"}],
               "scenarios": [{"id": "scenario-01", "title": "Secret Repair"}]}
    assert suggest_review_links(chapter, {"question": "Why do pods restart?"}) == (0, None)
