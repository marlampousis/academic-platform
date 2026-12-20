from pydantic import BaseModel, Field, field_validator, model_validator


class DegreeCreate(BaseModel):
    degree_type: str
    title: str
    field_of_study: str | None = None
    institution_name: str
    country: str | None = None
    start_year: int | None = Field(default=None, ge=1900, le=2100)
    end_year: int | None = Field(default=None, ge=1900, le=2100)

    @field_validator("degree_type", "title", "institution_name")
    @classmethod
    def required_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Degree fields cannot be blank")
        return value

    @model_validator(mode="after")
    def check_years(self):
        if self.start_year is not None and self.end_year is not None:
            if self.end_year < self.start_year:
                raise ValueError("end_year cannot be before start_year")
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