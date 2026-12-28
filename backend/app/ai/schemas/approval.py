from pydantic import BaseModel, Field, StrictBool


class ExtractionApprovalRequest(BaseModel):
    expected_version: int = Field(ge=1)
    confirm: StrictBool
