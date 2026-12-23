import re
from typing import Annotated, Literal
from urllib.parse import unquote, urlsplit

from pydantic import BaseModel, Field, field_validator, model_validator, StringConstraints, StrictBool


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


PublicationStatus = Literal["UNKNOWN", "SUBMITTED", "PREPRINT", "ACCEPTED", "PUBLISHED", "RETRACTED"]
AuthorName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]
Keyword = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


def validate_position(authors, position):
    if position is not None and (not authors or not 1 <= position <= len(authors)):
        raise ValueError("author_position must refer to an author in the ordered list, starting at 1")


class PublicationInput(BaseModel):
    authors: list[AuthorName] | None = None
    author_position: int | None = Field(default=None, ge=1, le=2147483647, strict=True)
    is_corresponding_author: StrictBool | None = None
    keywords: list[Keyword] | None = Field(default=None, max_length=30)
    peer_reviewed: StrictBool | None = None

    @field_validator("authors", "keywords")
    @classmethod
    def clean_lists(cls, values, info):
        if not values:
            return None
        if any("\x00" in item for item in values):
            raise ValueError("Invalid character in publication data")
        if info.field_name == "authors":
            # Different authors may share the same name. Preserve order and duplicates.
            return values
        unique = {}
        for keyword in values:
            unique.setdefault(keyword.casefold(), keyword)
        return list(unique.values())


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
    publication_status: PublicationStatus = "UNKNOWN"

    @model_validator(mode="after")
    def check_position(self):
        validate_position(self.authors, self.author_position)
        return self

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
    publication_status: PublicationStatus | None = None

    @model_validator(mode="after")
    def check_metadata(self):
        if "publication_status" in self.model_fields_set and self.publication_status is None:
            raise ValueError("Use UNKNOWN to clear publication_status")
        if "authors" in self.model_fields_set:
            validate_position(self.authors, self.author_position)
        return self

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
    publication_status: PublicationStatus = "UNKNOWN"
    authors: list[str] | None = None
    author_position: int | None = None
    is_corresponding_author: bool | None = None
    keywords: list[str] | None = None
    peer_reviewed: bool | None = None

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
