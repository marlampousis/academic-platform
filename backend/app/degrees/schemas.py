from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator


ShortName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
DegreeName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]
Year = Annotated[int, Field(ge=1900, le=2100)]


DegreeStatus = Literal["UNKNOWN", "IN_PROGRESS", "COMPLETED"]
ThesisTitle = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
ThesisAbstract = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20000)]
Keywords = Annotated[list[ShortName], Field(max_length=30)]


class ThesisInput(BaseModel):
    thesis_title: ThesisTitle | None = None
    thesis_abstract: ThesisAbstract | None = None
    thesis_keywords: Keywords | None = None

    @field_validator("thesis_keywords")
    @classmethod
    def distinct_keywords(cls, values):
        if not values:
            return None
        unique = {}
        for keyword in values:
            unique.setdefault(keyword.casefold(), keyword)
        return list(unique.values())


class DegreeCreate(ThesisInput):
    degree_status: DegreeStatus = "UNKNOWN"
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


class DegreeUpdate(ThesisInput):
    degree_status: DegreeStatus | None = None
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
        for field in self.model_fields_set & {"degree_type", "title", "institution_name", "degree_status"}:
            if getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


class DegreeRead(BaseModel):
    degree_status: DegreeStatus = "UNKNOWN"
    thesis_title: str | None = None
    thesis_abstract: str | None = None
    thesis_keywords: list[str] | None = None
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
