
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path
from typing import Any, Literal

from src.agent.schemas import (
    DetectedInfo,
    Manifest,
    SegmentationRequest,
    SegmentationResult,
    ToothOutput,
)
from src.utils.paths import FINETUNED_DIR, OUTPUT_DIR, find_annotation
from src.inference.predictor import output_sample_name, predict_single

# TD-17（Phase 1.2 修正）：原为 {.obj, .stl, .ply, .off}，但全部上游入口
# （upload.py / project_tools / skills / vlm / /segment / /segment-enhanced）
# 均只放行 .obj/.stl/.ply，且 QC 层同样拒绝 .off —— .off 为不可达死配置。
# 统一为三格式；直接调用本 API 传入 .off 将得到明确的格式错误。
ALLOWED_EXTENSIONS = {".obj", ".stl", ".ply"}
FDI_PATTERN = re.compile(r"^tooth_(\d+)\.(stl|glb)$", re.IGNORECASE)


class AutoNotImplemented(NotImplementedError):
    """自动判颌不可用（例如判颌模型缺失）。"""


class AutoLowConfidence(RuntimeError):
    """自动判颌置信度不足，需要用户明确指定上下颌。"""

    def __init__(self, predicted_jaw: str, confidence: float,
                 probabilities: dict | None = None) -> None:
        self.predicted_jaw = predicted_jaw
        self.confidence = float(confidence)
        self.probabilities = probabilities or {}
        super().__init__(
            f"自动判颌置信度不足：预测 {predicted_jaw}，"
            f"confidence={self.confidence:.3f}。请明确指定 --jaw lower 或 --jaw upper。")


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
    def __init__(self, *, policy: Any = None):
        self.root_dir = Path(__file__).resolve().parents[3]
        self._policy = policy

    def _input_policy(self) -> Any:
        """输入读取策略（M4-A5 / R-M3B-09）。

        未显式注入时按「项目根 + RE0_INPUT_ROOTS」约束——直接调本 API 的
        代码不再能读磁盘任意位置。CLI 由 ``src/agent/cli.py`` 显式传入
        ``InputPolicy.unrestricted_policy()``：命令行参数是操作者自己给的
        路径，与「模型从对话里提取的路径」不是同一种信任来源。
        """
        if self._policy is not None:
            return self._policy
        from src.agent.security.path_guard import policy_from_env
        return policy_from_env(self.root_dir, label="segmentation")

    def run(self, req: SegmentationRequest) -> SegmentationResult:
        from src.agent.security.path_guard import PathGuardError, resolve_input

        policy = self._input_policy()
        try:
            verified = resolve_input(req.input_path, policy=policy,
                                     base=self.root_dir)
        except PathGuardError as exc:
            # 保持 V4 的异常类型（FileNotFoundError / ValueError），把错误码
            # 放进消息里：既有调用方按类型 catch 的逻辑不受影响，同时能看见
            # 到底是越界、符号链接逃逸还是类型不符。
            if exc.code in ("input_not_found", "input_unreadable"):
                raise FileNotFoundError(exc.message) from exc
            raise ValueError(f"{exc.code}: {exc.message}") from exc
        input_path = verified.path

        # 已知残余风险（M4-A5 §5-2）：下面把**路径**交给 V4 predictor，
        # 而 predictor 是冻结文件、只收路径，所以「校验完成 → predictor
        # 打开文件」之间存在一个极窄的替换窗口。其余两个读取边界
        # （run_input_qc / load_mesh_for_classifier）已改为从已校验句柄读，
        # 窗口为零。这里不消除是刻意的：为了一个需要服务器同级写权限才能
        # 触发的窗口去改冻结文件，风险大于收益。若 M5 允许改 predictor，
        # 改为接收文件对象即可闭合。

        if not input_path.is_file():
            raise FileNotFoundError(f"输入文件不存在：{input_path}")

        if input_path.suffix.lower() not in ALLOWED_EXTENSIONS:
            raise ValueError(
                f"不支持的输入格式：{input_path.suffix}；"
                f"允许格式：{', '.join(sorted(ALLOWED_EXTENSIONS))}"
            )

        auto_info = None
        if req.jaw == "auto":
            # 延迟导入：显式指定 jaw 时不需要加载 torch/trimesh 分类器。
            from src.agent.tools.jaw_classifier import resolve_auto_jaw
            try:
                # 传入同一策略：这里已经是校验过的路径，但让分类器沿用
                # 同一份白名单，避免「上层放行、下层又按另一套规则判」。
                auto_info = resolve_auto_jaw(
                    input_path, confidence_threshold=0.70, policy=policy)
            except FileNotFoundError as exc:
                raise AutoNotImplemented(
                    f"{exc}\n（jaw=auto 需要先训练判颌分类器）") from exc

            jaw: Literal["lower", "upper"] = auto_info["jaw"]
            if auto_info.get("low_confidence"):
                raise AutoLowConfidence(
                    jaw,
                    float(auto_info["confidence"]),
                    auto_info.get("probabilities"),
                )
        else:
            jaw = req.jaw

        annotation_path = find_annotation(input_path.name, jaw)

        if req.mode == "auto":
            if annotation_path:
                mode = "cut"
                mode_source = "annotation"
            else:
                mode = "no_cut"
                mode_source = "no_annotation"
        else:
            mode = req.mode
            mode_source = "explicit"

        warnings = []
        if mode == "no_cut" and annotation_path is None:
            warnings.append("no_annotation")

        if mode == "cut" and annotation_path is None:
            raise SegmentationBackendError(
                f"mode=cut 需要标注文件，但未找到同颌标注：{input_path.name}"
            )

        detected = None
        if auto_info is not None:
            detected = DetectedInfo(
                jaw=jaw,
                jaw_confidence=float(auto_info["confidence"]),
                jaw_probabilities=auto_info.get("probabilities"),
                jaw_source="classifier",
                mode=mode,
                mode_source=mode_source,
                low_confidence=bool(auto_info.get("low_confidence", False)),
            )

        default_sample_id = output_sample_name(input_path.name, jaw)
        if req.output_dir:
            output_dir = Path(req.output_dir).expanduser().resolve()
            # V4.3.1：自定义输出目录时，sample_id 必须与真实目录同名，
            # 否则 manifest / get_sample_info / QC 会指向不存在的病例。
            sample_id = output_dir.name
        else:
            output_dir = Path(OUTPUT_DIR) / default_sample_id
            sample_id = default_sample_id

      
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
                # RE0-MODEL-PRIORITY-001：模型来源显式登记。本后端仅从
                # FINETUNED_DIR 加载，自研模型是唯一生产来源。
                "source": "RE0_SELF_TRAINED",
                "path": str(model_path.resolve()),
                "sha256": sha256_file(model_path),
            },
            re0_git=git_short_hash(self.root_dir),
            fdi_ids=[tooth.fdi_id for tooth in teeth],
            teeth=teeth,
            warnings=warnings,
            detected=detected,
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
            detected=detected,
        )
