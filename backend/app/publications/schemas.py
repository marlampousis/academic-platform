import re
from urllib.parse import unquote, urlsplit

from pydantic import BaseModel, Field, field_validator


def normalize_doi(value: str | None) -> str | None:
    """Normalize identifiers locally. A valid shape does not verify registration."""
    if value is None or not value.strip():
        return None
    value = value.strip()
    if re.match(r"^https?://(?:dx\.)?doi\.org/", value, re.I):
        value = unquote(urlsplit(value).path[1:], errors="strict")
    else:
        value = re.sub(r"^doi:\s*", "", value, flags=re.I)
    if len(value) > 255 or not re.fullmatch(r"10\.[0-9]{4,9}(?:\.[0-9]+)*/\S+", value):
        raise ValueError("Expected a DOI such as 10.1234/example")
    if not value.isprintable():
        raise ValueError("Invalid DOI characters")
    return value.lower()


class PublicationInput(BaseModel):
    @field_validator("doi", check_fields=False)
    @classmethod
    def validate_doi(cls, value: str | None) -> str | None:
        return normalize_doi(value)

    @field_validator("title", check_fields=False)
    @classmethod
    def validate_title(cls, value: str | None) -> str:
        if value is None or not value.strip():
            raise ValueError("title cannot be null or blank")
        return value.strip()


class PublicationCreate(PublicationInput):
    title: str
    abstract: str | None = None

    publication_type: str | None = None
    publication_year: int | None = Field(default=None, ge=1900, le=2100)

    doi: str | None = None
    journal_name: str | None = None
    conference_name: str | None = None
    publisher: str | None = None

    citation_count: int | None = Field(default=0, ge=0)

    openalex_id: str | None = None
    orcid_work_id: str | None = None


class PublicationUpdate(PublicationInput):
    title: str | None = None
    abstract: str | None = None

    publication_type: str | None = None
    publication_year: int | None = Field(default=None, ge=1900, le=2100)

    doi: str | None = None
    journal_name: str | None = None
    conference_name: str | None = None
    publisher: str | None = None

    citation_count: int | None = Field(default=None, ge=0)

    openalex_id: str | None = None
    orcid_work_id: str | None = None


class PublicationRead(BaseModel):
    id: int
    profile_id: int

    title: str
    abstract: str | None = None

    publication_type: str | None = None
    publication_year: int | None = None

    doi: str | None = None
    journal_name: str | None = None
    conference_name: str | None = None
    publisher: str | None = None

    citation_count: int | None = None

    openalex_id: str | None = None
    orcid_work_id: str | None = None

    class Config:
        from_attributes = True