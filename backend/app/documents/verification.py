"""Input for a human finding on one submitted evidence item.

The server supplies the evidence version, assignment, reviewer and timestamp.
An item with no finding is pending. A client cannot reset review history.
"""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class EvidenceDecision(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, frozen=True)

    status: Literal["VERIFIED", "REJECTED"]
    rejection_reason: str | None = Field(default=None, min_length=1, max_length=2000)

    @model_validator(mode="after")
    def check_reason(self):
        if self.status == "REJECTED" and self.rejection_reason is None:
            raise ValueError("A rejection requires a reason")
        if self.status == "VERIFIED" and self.rejection_reason is not None:
            raise ValueError("A verified item cannot have a rejection reason")
        if self.rejection_reason and "\x00" in self.rejection_reason:
            raise ValueError("Invalid character in rejection reason")
        return self
