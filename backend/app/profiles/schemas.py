import re

from pydantic import BaseModel, field_validator


class AcademicProfileInput(BaseModel):
    @field_validator("orcid_id", check_fields=False)
    @classmethod
    def validate_orcid(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        value = re.sub(r"^https?://orcid\.org/", "", value.strip(), flags=re.I).upper()
        if not re.fullmatch(r"(?:[0-9]{4}-[0-9]{4}-[0-9]{4}-[0-9]{3}|[0-9]{15})[0-9X]", value):
            raise ValueError("Invalid ORCID format")
        digits = value.replace("-", "")
        total = 0
        for digit in digits[:-1]:
            total = (total + int(digit)) * 2
        if digits[-1] != "0123456789X"[(12 - total % 11) % 11]:
            raise ValueError("Invalid ORCID check digit")
        return "-".join(digits[i:i + 4] for i in range(0, 16, 4))


class AcademicProfileCreate(AcademicProfileInput):
    institution_id: int | None = None
    department_id: int | None = None

    academic_rank_id: int | None = None
    specialization: str | None = None
    research_areas: str | None = None
    orcid_id: str | None = None
    biography: str | None = None


class AcademicProfileUpdate(AcademicProfileInput):
    institution_id: int | None = None
    department_id: int | None = None

    academic_rank_id: int | None = None
    specialization: str | None = None
    research_areas: str | None = None
    orcid_id: str | None = None
    biography: str | None = None


class AcademicProfileRead(BaseModel):
    id: int

    user_id: int
    institution_id: int | None = None
    department_id: int | None = None

    academic_rank_id: int | None = None
    specialization: str | None = None
    research_areas: str | None = None
    orcid_id: str | None = None
    biography: str | None = None

    class Config:
        from_attributes = True