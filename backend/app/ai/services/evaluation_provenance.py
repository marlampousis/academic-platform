"""Internal links from the original assessment to its inputs, before later edits."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, PositiveInt


PROMPT_VERSION = "committee-assessment-v1"
KNOWN_PROMPTS = frozenset({PROMPT_VERSION})


class EvaluationProvenance(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="forbid")
    schema_version: Literal[1]
    run_id: PositiveInt
    provider: str
    model_name: str
    prompt_version: str
    source_artifact_id: PositiveInt
    source_run_id: PositiveInt
    source_evidence: Literal["SUBMISSION_SNAPSHOT", "LEGACY_UNKNOWN"]
    source_approval_id: PositiveInt | None
    feedback_event_ids: list[PositiveInt]


def build_trace(*, run, report, application_id, source_id, history, prompt=PROMPT_VERSION):
    if (report.artifact_id != source_id or report.matching_draft.application_id != application_id
            or prompt not in KNOWN_PROMPTS or not run.provider or not run.model_name):
        raise ValueError("Invalid assessment source or run")
    source = report.citations.source if report.citations is not None else "LEGACY_UNKNOWN"
    if source == "DRAFT_AT_MATCH":
        raise ValueError("Draft previews cannot support committee assessments")
    ids = []
    for event in history:
        if event["artifact_id"] != source_id or event["event_id"] in ids:
            raise ValueError("Invalid feedback reference")
        ids.append(event["event_id"])
    return EvaluationProvenance(
        schema_version=1, run_id=run.id, provider=run.provider, model_name=run.model_name,
        prompt_version=prompt, source_artifact_id=source_id, source_run_id=report.run_id,
        source_evidence=source, feedback_event_ids=ids,
        source_approval_id=report.provenance.approval.id if report.provenance else None,
    )


def verify_trace(raw, *, run, report, application_id, source_id, history):
    saved = EvaluationProvenance.model_validate(raw)
    # Feedback can be appended after generation. Validate only the recorded inputs.
    recorded = set(saved.feedback_event_ids)
    selected = [event for event in history if event["event_id"] in recorded]
    expected = build_trace(run=run, report=report, application_id=application_id,
                           source_id=source_id, history=selected, prompt=saved.prompt_version)
    if saved != expected:
        raise ValueError("Assessment provenance mismatch")
    return saved
