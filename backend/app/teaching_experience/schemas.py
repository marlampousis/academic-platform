import re

from pydantic import BaseModel, Field, field_validator


def normalize_academic_year(value: str | None) -> str | None:
    if value is None or not value.strip():
        return None
    match = re.fullmatch(r"([0-9]{4})\s*[-–/]\s*([0-9]{4})", value.strip())
    if not match or int(match[2]) != int(match[1]) + 1:
        raise ValueError("Use consecutive academic years, e.g. 2024-2025")
    return f"{match[1]}-{match[2]}"


class TeachingExperienceInput(BaseModel):
    @field_validator("course_title", check_fields=False)
    @classmethod
    def validate_title(cls, value: str | None) -> str:
        if value is None or not value.strip():
            raise ValueError("course_title cannot be null or blank")
        return value.strip()

    @field_validator("academic_year", check_fields=False)
    @classmethod
    def validate_year(cls, value: str | None) -> str | None:
        return normalize_academic_year(value)


class TeachingExperienceCreate(TeachingExperienceInput):
    course_title: str
    institution_name: str | None = None
    department_name: str | None = None

    academic_year: str | None = None
    semester: str | None = None
    course_level: str | None = None
    teaching_role: str | None = None

    hours_per_week: int | None = Field(default=None, ge=0, le=80)
    description: str | None = None


class TeachingExperienceUpdate(TeachingExperienceInput):
    course_title: str | None = None
    institution_name: str | None = None
    department_name: str | None = None

    academic_year: str | None = None
    semester: str | None = None
    course_level: str | None = None
    teaching_role: str | None = None

    hours_per_week: int | None = Field(default=None, ge=0, le=80)
    description: str | None = None


class TeachingExperienceRead(BaseModel):
    id: int
    profile_id: int

    course_title: str
    institution_name: str | None = None
    department_name: str | None = None

    academic_year: str | None = None
    semester: str | None = None
    course_level: str | None = None
    teaching_role: str | None = None

    hours_per_week: int | None = None
    description: str | None = None

    class Config:
        from_attributes = True