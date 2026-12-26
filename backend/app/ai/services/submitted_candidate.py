"""Project immutable academic evidence into the existing candidate AI schema."""
from app.ai.schemas.candidate_context import (
    CandidateAcademicContext, DegreeEvidence, PublicationEvidence,
    ResearchProjectEvidence, TeachingEvidence,
)


class SubmittedEvidenceUnavailable(Exception):
    """Missing or inconsistent submitted evidence requires manual review."""


def submitted_candidate(application, payload):
    try:
        profile = payload["profile"]
        if (payload["schema_version"] != 1
                or payload["application_id"] != application.id
                or payload["position_id"] != application.position_id
                or profile["id"] != application.profile_id):
            raise SubmittedEvidenceUnavailable()

        def records(key, schema):
            result = []
            seen = set()
            for item in payload[key]:
                # Do not forward author names, attachments or private profile fields.
                fields = {k: item[k] for k in schema.model_fields if k in item}
                if schema is PublicationEvidence:
                    fields["author_count"] = len(item["authors"]) if item.get("authors") else None
                record = schema.model_validate(fields)
                if record.id in seen:
                    raise SubmittedEvidenceUnavailable()
                seen.add(record.id)
                result.append(record)
            return result

        return CandidateAcademicContext(
            profile_id=profile["id"], user_id=application.user_id,
            specialization=profile.get("specialization"), research_areas=profile.get("research_areas"),
            degrees=records("degrees", DegreeEvidence),
            publications=records("publications", PublicationEvidence),
            research_projects=records("research_projects", ResearchProjectEvidence),
            teaching_experience=records("teaching_experience", TeachingEvidence),
        )
    except (AttributeError, KeyError, TypeError, ValueError) as exc:
        raise SubmittedEvidenceUnavailable() from exc
