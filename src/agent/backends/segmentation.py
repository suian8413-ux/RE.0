
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path
from typing import Literal

from src.agent.schemas import (
    Manifest,
    SegmentationRequest,
    SegmentationResult,
    ToothOutput,
)
from src.utils.paths import FINETUNED_DIR, OUTPUT_DIR, find_annotation
from src.inference.predictor import output_sample_name, predict_single

ALLOWED_EXTENSIONS = {".obj", ".stl", ".ply", ".off"}
FDI_PATTERN = re.compile(r"^tooth_(\d+)\.(stl|glb)$", re.IGNORECASE)


class AutoNotImplemented(NotImplementedError):
    """自动判断上下颌暂未实现。"""


class SegmentationBackendError(RuntimeError):
    """分割 Backend 执行失败。"""


def sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def git_short_hash(root_dir: str | Path) -> str:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=str(root_dir),
            capture_output=True,
            text=True,
            timeout=5,
            check=True,
        )
        return result.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return "unknown"


class SegmentationBackend:
    def __init__(self):
        self.root_dir = Path(__file__).resolve().parents[3]

    def run(self, req: SegmentationRequest) -> SegmentationResult:
        input_path = Path(req.input_path).expanduser().resolve()

        if req.jaw == "auto":
            raise AutoNotImplemented("jaw=auto 暂未实现，请明确指定 lower 或 upper。")

        if not input_path.is_file():
            raise FileNotFoundError(f"输入文件不存在：{input_path}")

        if input_path.suffix.lower() not in ALLOWED_EXTENSIONS:
            raise ValueError(
                f"不支持的输入格式：{input_path.suffix}；"
                f"允许格式：{', '.join(sorted(ALLOWED_EXTENSIONS))}"
            )

        jaw: Literal["lower", "upper"] = req.jaw
        annotation_path = find_annotation(input_path.name, jaw)

        if req.mode == "auto":
            if annotation_path:
                mode = "cut"
            else:
                mode = "no_cut"
        else:
            mode = req.mode

        warnings = []
        if mode == "no_cut" and annotation_path is None:
            warnings.append("no_annotation")

        if mode == "cut" and annotation_path is None:
            raise SegmentationBackendError(
                f"mode=cut 需要标注文件，但未找到同颌标注：{input_path.name}"
            )

        sample_id = output_sample_name(input_path.name, jaw)
        if req.output_dir:
            output_dir = Path(req.output_dir).expanduser().resolve()
        else:
            output_dir = Path(OUTPUT_DIR) / sample_id

      
        if output_dir.exists() and any(output_dir.iterdir()):
            if not req.overwrite:
                raise FileExistsError(
                    f"output_exists：输出目录非空：{output_dir}。"
                    "如确认覆盖，请设置 overwrite=True。"
                )
            # 仅清理旧的牙齿导出文件和清单，不删除其他文件
            for old_file in output_dir.iterdir():
                if not old_file.is_file():
                    continue
                if (
                    FDI_PATTERN.match(old_file.name)
                    or old_file.name == "manifest.json"
                    or old_file.name == "manifest.json.tmp"
                ):
                    old_file.unlink()

        model_path = Path(FINETUNED_DIR) / f"{jaw}_unet_best.pth"

        if not model_path.is_file():
            raise FileNotFoundError(f"模型文件不存在：{model_path}")

        output_dir.mkdir(parents=True, exist_ok=True)

        # 复用原有预测流程，不修改 predictor.py。
        predictions = predict_single(
            file_path=str(input_path),
            jaw_type=jaw,
            base_name=input_path.stem,
            output_dir=str(output_dir),
            on_missing_anchor="pass",
        )

        if not predictions:
            raise SegmentationBackendError(
                "no_teeth：推理结束，但没有生成牙齿结果。"
            )

        # 从磁盘扫描最终文件，确保清单与真实文件一致。
        tooth_files: dict[int, dict[str, str]] = {}
        for file_path in output_dir.iterdir():
            match = FDI_PATTERN.match(file_path.name)
            if not match or not file_path.is_file():
                continue

            fdi_id = int(match.group(1))
            extension = match.group(2).lower()
            tooth_files.setdefault(fdi_id, {})[extension] = str(file_path.resolve())

        teeth = []
        for fdi_id, files in sorted(tooth_files.items()):
            if "stl" not in files or "glb" not in files:
                continue
            teeth.append(
                ToothOutput(
                    fdi_id=fdi_id,
                    stl_path=files["stl"],
                    glb_path=files["glb"],
                )
            )

        if not teeth:
            raise SegmentationBackendError(
                "no_teeth：未找到成对的 tooth_<FDI>.stl 和 tooth_<FDI>.glb 文件。"
            )

        manifest = Manifest(
            sample_id=sample_id,
            jaw=jaw,
            mode=mode,
            status="success",
            input={
                "path": str(input_path),
                "sha256": sha256_file(input_path),
            },
            model={
                "path": str(model_path.resolve()),
                "sha256": sha256_file(model_path),
            },
            re0_git=git_short_hash(self.root_dir),
            fdi_ids=[tooth.fdi_id for tooth in teeth],
            teeth=teeth,
            warnings=warnings,
        )

        manifest_path = output_dir / "manifest.json"
        temporary_path = output_dir / "manifest.json.tmp"
        with open(temporary_path, "w", encoding="utf-8") as file:
            file.write(
                json.dumps(
                    manifest.model_dump(mode="json"),
                    ensure_ascii=False,
                    indent=2,
                )
            )
            file.write("\n")
        os.replace(temporary_path, manifest_path)

        return SegmentationResult(
            status="success",
            sample_id=sample_id,
            jaw=jaw,
            mode=mode,
            output_dir=str(output_dir.resolve()),
            fdi_ids=[tooth.fdi_id for tooth in teeth],
            warnings=warnings,
            manifest_path=str(manifest_path.resolve()),
        )
