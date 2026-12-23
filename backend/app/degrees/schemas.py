from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator


ShortName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
DegreeName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]
Year = Annotated[int, Field(ge=1900, le=2100)]


class DegreeCreate(BaseModel):
    degree_type: ShortName
    title: DegreeName
    field_of_study: str | None = Field(default=None, max_length=255)
    institution_name: DegreeName
    country: str | None = Field(default=None, max_length=100)
    start_year: Year | None = None
    end_year: Year | None = None

    @model_validator(mode="after")
    def check_years(self):
        if self.start_year is not None and self.end_year is not None:
            if self.end_year < self.start_year:
                raise ValueError("end_year cannot be before start_year")
        return self


class DegreeUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    degree_type: ShortName | None = None
    title: DegreeName | None = None
    field_of_study: str | None = Field(default=None, max_length=255)
    institution_name: DegreeName | None = None
    country: str | None = Field(default=None, max_length=100)
    start_year: Year | None = None
    end_year: Year | None = None

    @model_validator(mode="after")
    def check_changes(self):
        if not self.model_fields_set:
            raise ValueError("Provide at least one degree field")
        for field in self.model_fields_set & {"degree_type", "title", "institution_name"}:
            if getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


class DegreeRead(BaseModel):
    id: int
    profile_id: int
    degree_type: str
    title: str
    field_of_study: str | None = None
    institution_name: str
    country: str | None = None
    start_year: int | None = None
    end_year: int | None = None

    class Config:
        from_attributes = True
