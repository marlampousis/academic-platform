import re

from pydantic import BaseModel, Field, field_validator


def normalize_academic_year(value: str | None) -> str | None:
    if value is None or not value.strip():
        return None
    match = re.fullmatch(r"([0-9]{4})\s*[-–/]\s*([0-9]{4})", value.strip())
    if not match or int(match[1]) == 0 or int(match[2]) != int(match[1]) + 1:
        raise ValueError("Use consecutive academic years, e.g. 2024-2025")
    return f"{match[1]}-{match[2]}"


class TeachingExperienceInput(BaseModel):
    institution_name: str | None = Field(default=None, max_length=255)
    department_name: str | None = Field(default=None, max_length=255)
    academic_year: str | None = None
    semester: str | None = Field(default=None, max_length=50)
    course_level: str | None = Field(default=None, max_length=100)
    teaching_role: str | None = Field(default=None, max_length=100)
    hours_per_week: int | None = Field(default=None, ge=0, le=80)
    description: str | None = None

    @field_validator("*", mode="before")
    @classmethod
    def clean_input(cls, value, info):
        if info.field_name == "hours_per_week" and isinstance(value, bool):
            raise ValueError("Weekly hours must be a number")
        if isinstance(value, str):
            if "\x00" in value:
                raise ValueError("Invalid text character")
            if info.field_name != "hours_per_week":
                return value.strip() or None
        return value

    @field_validator("course_title", check_fields=False)
    @classmethod
    def validate_title(cls, value):
        if value is None:
            raise ValueError("Course title cannot be blank")
        return value

    @field_validator("academic_year")
    @classmethod
    def validate_year(cls, value):
        return normalize_academic_year(value)


class TeachingExperienceCreate(TeachingExperienceInput):
    course_title: str = Field(max_length=255)


class TeachingExperienceUpdate(TeachingExperienceInput):
    course_title: str | None = Field(default=None, max_length=255)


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
