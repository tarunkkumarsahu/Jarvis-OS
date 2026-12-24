"""Pure helpers for selecting and evaluating local wake-word models."""


def find_wake_model_key(model_names, phrase: str = "hey jarvis") -> str:
    """Resolve the bundled model key across space/underscore/version variants."""
    normalized = phrase.strip().lower().replace(" ", "_")
    for name in model_names:
        candidate = str(name).strip().lower().replace(" ", "_")
        if normalized in candidate:
            return str(name)
    raise ValueError(f"No local wake-word model found for {phrase!r}.")


def is_wake_score_triggered(
    scores: dict[str, float],
    model_key: str,
    threshold: float,
) -> bool:
    """Apply the configured threshold to the selected model only."""
    bounded_threshold = max(0.0, min(float(threshold), 1.0))
    return float(scores.get(model_key, 0.0)) >= bounded_threshold
