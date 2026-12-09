
"""Streamlit helpers for human academic evaluation editing."""


def parse_editable_list(text: str) -> list[str]:
    """Convert one-item-per-line text into a clean list."""
    if not isinstance(text, str):
        raise ValueError("List input must be text")

    return [
        item.strip()
        for item in text.splitlines()
        if item.strip()
    ]


def build_evaluation_edit_payload(
    *,
    criterion_id: int,
    expected_version: int,
    assessment: str,
    strengths: str,
    weaknesses: str,
    missing_information: str,
    uncertainty: str,
    reason: str,
) -> dict:
    """
    Prepare an API payload for a human correction.

    Preserve criterion identity and use optimistic
    concurrency through expected_version.
    """

    if type(criterion_id) is not int or criterion_id <= 0:
        raise ValueError("Invalid criterion ID")

    if type(expected_version) is not int or expected_version <= 0:
        raise ValueError("Invalid review version")

    if not isinstance(assessment, str) or not assessment.strip():
        raise ValueError("Assessment is required")

    if not isinstance(reason, str) or not reason.strip():
        raise ValueError("A correction reason is required")

    if not isinstance(uncertainty, str):
        raise ValueError("Uncertainty must be text")

    return {
        "criterion_id": criterion_id,
        "expected_version": expected_version,
        "assessment": assessment.strip(),
        "strengths": parse_editable_list(strengths),
        "weaknesses": parse_editable_list(weaknesses),
        "missing_information": parse_editable_list(
            missing_information
        ),
        "uncertainty": uncertainty.strip(),
        "reason": reason.strip(),
    }
