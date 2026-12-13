from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, EmailStr, Field


class InputModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Login(InputModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=256)


class SettingsPatch(InputModel):
    confidence_threshold: float = Field(ge=0.10, le=0.99, allow_inf_nan=False)
    alert_cooldown_seconds: int = Field(ge=1, le=3600)


class Heartbeat(InputModel):
    monitoring_active: bool
    model_name: str = Field(min_length=1, max_length=120)
    camera_source: str = Field(default="laptop-webcam-0", min_length=1, max_length=100)


class Elephant(InputModel):
    confidence: float = Field(ge=0, le=1, allow_inf_nan=False)
    x: int = Field(ge=0)
    y: int = Field(ge=0)
    width: int = Field(gt=0)
    height: int = Field(gt=0)


class DetectionInput(InputModel):
    elephants: list[Elephant] | None = None
    detected_class: Literal["elephant"] = "elephant"
    confidence: float = Field(ge=0, le=1, allow_inf_nan=False)
    detected_at: AwareDatetime
    camera_source: str = Field(min_length=1, max_length=100)
    model_name: str = Field(min_length=1, max_length=120)
