from datetime import date
from decimal import Decimal

from pydantic import BaseModel, Field, field_validator


class ResearchProjectInput(BaseModel):
    acronym: str | None = Field(default=None, max_length=100)
    funding_program: str | None = Field(default=None, max_length=255)
    funding_organization: str | None = Field(default=None, max_length=255)
    role: str | None = Field(default=None, max_length=100)
    status: str | None = Field(default=None, max_length=50)
    funding_amount: Decimal | None = Field(default=None, ge=0, max_digits=15, decimal_places=2)
    start_date: date | None = None
    end_date: date | None = None
    project_identifier: str | None = Field(default=None, max_length=255)
    website_url: str | None = Field(default=None, max_length=255)
    keywords: str | None = None
    description: str | None = None

    @field_validator("*", mode="before")
    @classmethod
    def clean_text(cls, value, info):
        if isinstance(value, str):
            if "\x00" in value:
                raise ValueError("Invalid text character")
            if info.field_name not in {"funding_amount", "start_date", "end_date"}:
                return value.strip() or None
        return value

    @field_validator("title", check_fields=False)
    @classmethod
    def require_title(cls, value):
        if value is None:
            raise ValueError("Project title cannot be blank")
        return value

    @field_validator("end_date")
    @classmethod
    def validate_dates(cls, end_date, info):
        start = info.data.get("start_date")
        if start and end_date and end_date < start:
            raise ValueError("end_date cannot be before start_date")
        return end_date


class ResearchProjectCreate(ResearchProjectInput):
    title: str = Field(max_length=500)
    currency: str | None = Field(default="EUR", max_length=10)


class ResearchProjectUpdate(ResearchProjectInput):
    title: str | None = Field(default=None, max_length=500)
    currency: str | None = Field(default=None, max_length=10)


class ResearchProjectRead(BaseModel):
    id: int
    profile_id: int

    title: str
    acronym: str | None = None

    funding_program: str | None = None
    funding_organization: str | None = None

    role: str | None = None
    status: str | None = None

    funding_amount: Decimal | None = None
    currency: str | None = None

    start_date: date | None = None
    end_date: date | None = None

    project_identifier: str | None = None
    website_url: str | None = None

    keywords: str | None = None
    description: str | None = None

    class Config:
        from_attributes = True
