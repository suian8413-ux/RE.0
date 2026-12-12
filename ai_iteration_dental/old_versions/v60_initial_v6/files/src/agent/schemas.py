
from typing import Literal

from pydantic import BaseModel, Field


class SegmentationRequest(BaseModel):
    input_path: str
    jaw: Literal["lower", "upper", "auto"] = "lower"
    mode: Literal["auto", "cut", "no_cut"] = "auto"
    output_dir: str | None = None
    overwrite: bool = False


class ToothOutput(BaseModel):
    fdi_id: int
    stl_path: str
    glb_path: str


class DetectedInfo(BaseModel):
    """自动判颌/模式的结果；仅在 jaw=auto 时写入。"""

    jaw: Literal["lower", "upper"]
    jaw_confidence: float
    jaw_probabilities: dict[str, float] | None = None
    jaw_source: str = "classifier"
    mode: Literal["cut", "no_cut"] | None = None
    mode_source: str | None = None
    low_confidence: bool = False


class Manifest(BaseModel):
    schema_version: str = "1.0"
    sample_id: str
    jaw: Literal["lower", "upper"]
    mode: Literal["cut", "no_cut"]
    status: str
    input: dict
    model: dict
    re0_git: str
    fdi_ids: list[int] = Field(default_factory=list)
    teeth: list[ToothOutput] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    detected: DetectedInfo | None = None


class SegmentationResult(BaseModel):
    status: str
    sample_id: str
    jaw: Literal["lower", "upper"]
    mode: Literal["cut", "no_cut"]
    output_dir: str
    fdi_ids: list[int] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    manifest_path: str | None = None
    detected: DetectedInfo | None = None
