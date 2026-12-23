import re
from typing import Annotated
from urllib.parse import unquote, urlsplit

from pydantic import BaseModel, Field, field_validator, StringConstraints


def normalize_doi(value: str | None) -> str | None:
    """Normalize identifiers locally. A valid shape does not verify registration."""
    if value is None or not value.strip():
        return None
    value = value.strip()
    if re.match(r"^https?://(?:dx\.)?doi\.org/", value, re.I):
        value = unquote(urlsplit(value).path[1:], errors="strict")
    else:
        value = re.sub(r"^doi:\s*", "", value, flags=re.I)
    value = value.lower()
    if len(value) > 255 or not re.fullmatch(r"10\.[0-9]{4,9}(?:\.[0-9]+)*/\S+", value):
        raise ValueError("Expected a DOI such as 10.1234/example")
    if not value.isprintable():
        raise ValueError("Invalid DOI characters")
    return value


PublicationTitle = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
PublicationType = Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)]
PublicationText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=255)]


class PublicationInput(BaseModel):
    # PostgreSQL text columns cannot store a zero byte.
    @field_validator("*", mode="before")
    @classmethod
    def reject_zero_byte(cls, value):
        if isinstance(value, str) and "\x00" in value:
            raise ValueError("Invalid character in publication data")
        return value

    @field_validator("publication_type", "journal_name", "conference_name",
                     "publisher", "openalex_id", "orcid_work_id", check_fields=False)
    @classmethod
    def empty_metadata(cls, value):
        return value or None

    @field_validator("doi", check_fields=False)
    @classmethod
    def validate_doi(cls, value: str | None) -> str | None:
        return normalize_doi(value)

    @field_validator("title", check_fields=False)
    @classmethod
    def validate_title(cls, value: str | None) -> str:
        if value is None:
            raise ValueError("title cannot be null")
        return value


class PublicationCreate(PublicationInput):
    title: PublicationTitle
    abstract: str | None = None

    publication_type: PublicationType | None = None
    publication_year: int | None = Field(default=None, ge=1900, le=2100)

    doi: str | None = None
    journal_name: PublicationText | None = None
    conference_name: PublicationText | None = None
    publisher: PublicationText | None = None

    citation_count: int | None = Field(default=0, ge=0, le=2147483647)

    openalex_id: PublicationText | None = None
    orcid_work_id: PublicationText | None = None


class PublicationUpdate(PublicationInput):
    title: PublicationTitle | None = None
    abstract: str | None = None

    publication_type: PublicationType | None = None
    publication_year: int | None = Field(default=None, ge=1900, le=2100)

    doi: str | None = None
    journal_name: PublicationText | None = None
    conference_name: PublicationText | None = None
    publisher: PublicationText | None = None

    citation_count: int | None = Field(default=None, ge=0, le=2147483647)

    openalex_id: PublicationText | None = None
    orcid_work_id: PublicationText | None = None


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
