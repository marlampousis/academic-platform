"""Read the academic evidence for a new submission in one PostgreSQL statement.

Internal preparation only. This does not persist a snapshot or read file bytes.
Never reconstruct an earlier submission using today's profile.
"""
from sqlalchemy import text
from sqlalchemy.orm import Session


# Explicit projections keep future private columns out of the evidence payload.
# Both the table and link column are constants, never request parameters.
_RECORDS = {
    "degrees": ("degree_id", """
        id, degree_type, title, field_of_study, institution_name, country,
        start_year, end_year, degree_status, thesis_title, thesis_abstract, thesis_keywords
    """),
    "publications": ("publication_id", """
        id, title, abstract, publication_type, publication_year, doi, journal_name,
        conference_name, publisher, citation_count, openalex_id, orcid_work_id,
        publication_status, authors, author_position, is_corresponding_author,
        keywords, peer_reviewed
    """),
    "research_projects": ("research_project_id", """
        id, title, acronym, funding_program, funding_organization, role, status,
        CAST(funding_amount AS text) AS funding_amount, currency, start_date,
        end_date, project_identifier, website_url, keywords, description
    """),
    "teaching_experience": ("teaching_experience_id", """
        id, course_title, institution_name, department_name, academic_year,
        semester, course_level, teaching_role, hours_per_week, description
    """),
}


def _collection(table, key, fields):
    return f"""
        '{table}', COALESCE((
            SELECT jsonb_agg(to_jsonb(record_data) ORDER BY record_data.id)
            FROM (
                SELECT {fields}, ARRAY(
                    SELECT l.document_id FROM credential_documents l
                    JOIN attached d ON d.id = l.document_id
                    WHERE l.{key} = cred.id ORDER BY l.document_id
                ) AS document_ids
                FROM {table} cred WHERE cred.profile_id = a.profile_id
            ) record_data
        ), '[]'::jsonb)
    """


_COLLECTIONS = ",\n".join(_collection(t, k, fields) for t, (k, fields) in _RECORDS.items())
_CAPTURE = text(f"""
    WITH draft AS (
        SELECT id, user_id, position_id, profile_id
        FROM applications
        WHERE id = :application_id AND user_id = :owner_id AND status = 'DRAFT'
          AND submitted_at IS NULL
    ), attached AS (
        SELECT d.id, d.file_name, d.file_type, d.document_type_id,
               dt.code AS document_type_code, ad.id AS attachment_id,
               d.user_id = a.user_id AND
               (d.profile_id IS NULL OR d.profile_id = a.profile_id) AS owned
        FROM draft a
        JOIN application_documents ad ON ad.application_id = a.id
        JOIN documents d ON d.id = ad.document_id
        JOIN document_types dt ON dt.id = d.document_type_id
    )
    SELECT jsonb_build_object(
        'schema_version', 1, 'application_id', a.id, 'position_id', a.position_id,
        'profile', jsonb_build_object(
            'id', p.id, 'institution_id', p.institution_id,
            'department_id', p.department_id, 'academic_rank_id', p.academic_rank_id,
            'specialization', p.specialization, 'research_areas', p.research_areas,
            'orcid_id', p.orcid_id, 'biography', p.biography
        ),
        'documents', COALESCE((
            SELECT jsonb_agg((to_jsonb(d) - 'owned') ORDER BY d.id) FROM attached d
        ), '[]'::jsonb),
        {_COLLECTIONS}
    )
    FROM draft a JOIN academic_profiles p ON p.id = a.profile_id AND p.user_id = a.user_id
    WHERE NOT EXISTS (SELECT 1 FROM attached WHERE owned IS NOT TRUE)
""")


def collect_draft_evidence(db: Session, *, application_id: int, owner_id: int) -> dict:
    """Return detached metadata. Pass the authenticated owner's ID from the server."""
    payload = db.execute(_CAPTURE, {
        "application_id": application_id, "owner_id": owner_id,
    }).scalar_one_or_none()
    if payload is None:
        raise ValueError("No accessible draft with consistent evidence ownership")
    return payload
