"""What the API accepts when a citizen submits a report (contracts.md section 3).

The server decides id, reporter_id and created_at itself, so a client cannot
send them. The checks mirror the web form (web/lib/validation.ts), because the
form can be bypassed and the API must not trust it.
"""
from typing import List, Literal, Optional
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

Language = Literal["en", "ur", "roman_ur", "ps"]
Module = Literal["complaint", "emergency"]
EmergencyNeed = Literal["rescue_stranded", "medical", "food_water", "shelter", "road_blocked", "other"]
VulnerableGroup = Literal["children", "elderly", "injured", "pregnant", "disabled"]

MAX_TEXT_LENGTH = 1000
MAX_PHOTOS = 5
MAX_URL_LENGTH = 2000
# A rough box around Pakistan (same as the web form)
PAKISTAN_BOUNDS = {"min_lat": 23.5, "max_lat": 37.2, "min_lng": 60.8, "max_lng": 77.9}


def _check_url(value: str) -> str:
    parsed = urlparse(value)
    if parsed.scheme not in ("http", "https") or not parsed.netloc or len(value) > MAX_URL_LENGTH:
        raise ValueError("must be a web address starting with http:// or https://")
    return value


class EmergencyDetails(BaseModel):
    people_count: Optional[int] = Field(default=None, ge=0, le=10000)
    needs: List[EmergencyNeed] = Field(default_factory=list)
    vulnerable: List[VulnerableGroup] = Field(default_factory=list)


class ReportCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")  # id, reporter_id and created_at are refused

    module: Module = "complaint"
    text: Optional[str] = None
    voice_url: Optional[str] = None
    photo_urls: List[str] = Field(default_factory=list)
    lat: float = Field(allow_inf_nan=False)
    lng: float = Field(allow_inf_nan=False)
    language: Language
    emergency: Optional[EmergencyDetails] = None

    @field_validator("text")
    @classmethod
    def _text(cls, v):
        if v is None:
            return None
        v = v.strip()
        if len(v) > MAX_TEXT_LENGTH:
            raise ValueError(f"The description is too long ({len(v)} characters). The maximum is {MAX_TEXT_LENGTH}.")
        return v or None

    @field_validator("voice_url")
    @classmethod
    def _voice(cls, v):
        return None if v is None else _check_url(v)

    @field_validator("photo_urls")
    @classmethod
    def _photos(cls, v):
        if len(v) > MAX_PHOTOS:
            raise ValueError(f"You can add up to {MAX_PHOTOS} photos.")
        return [_check_url(u) for u in v]

    @model_validator(mode="after")
    def _whole_report(self):
        if not (self.text or self.photo_urls or self.voice_url):
            raise ValueError("Please add a description, a photo or a voice note.")
        b = PAKISTAN_BOUNDS
        if not (b["min_lat"] <= self.lat <= b["max_lat"] and b["min_lng"] <= self.lng <= b["max_lng"]):
            raise ValueError("The location is outside Pakistan. CivicPulse only accepts reports from Pakistan.")
        if self.module == "emergency" and self.emergency is None:
            raise ValueError("An emergency report needs the emergency details.")
        if self.module == "complaint" and self.emergency is not None:
            raise ValueError("A complaint report cannot have emergency details.")
        return self


def first_error_message(exc: ValidationError) -> str:
    """One short, readable message for the contract's error format."""
    err = exc.errors()[0]
    where = ".".join(str(p) for p in err["loc"])
    msg = err["msg"]
    if msg.startswith("Value error, "):
        msg = msg[len("Value error, "):]
    return f"{where}: {msg}" if where else msg
