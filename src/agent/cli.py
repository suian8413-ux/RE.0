
import argparse
import json
import sys

from pydantic import ValidationError

from src.agent.backends.segmentation import (
    AutoNotImplemented,
    SegmentationBackend,
    SegmentationBackendError,
)
from src.agent.schemas import SegmentationRequest


def main():
    parser = argparse.ArgumentParser(
        description="RE.0 牙齿分割 Backend"
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    segment_parser = subparsers.add_parser(
        "segment",
        help="执行牙齿分割",
    )
    segment_parser.add_argument("--input", required=True, help="输入模型文件路径")
    segment_parser.add_argument(
        "--jaw",
        choices=["lower", "upper", "auto"],
        required=True,
        help="目标颌位",
    )
    segment_parser.add_argument(
        "--mode",
        choices=["auto", "cut", "no_cut"],
        default="auto",
        help="裁切模式",
    )
    segment_parser.add_argument("--out", default=None, help="输出目录")
    segment_parser.add_argument(
        "--overwrite",
        action="store_true",
        help="允许覆盖已有输出",
    )
    segment_parser.add_argument(
        "--json",
        action="store_true",
        help="以 JSON 格式输出结果",
    )

    args = parser.parse_args()

    try:
        request = SegmentationRequest(
            input_path=args.input,
            jaw=args.jaw,
            mode=args.mode,
            output_dir=args.out,
            overwrite=args.overwrite,
        )
        result = SegmentationBackend().run(request)

        if args.json:
            print(result.model_dump_json(indent=2))
        else:
            print(f"状态：{result.status}")
            print(f"样本：{result.sample_id}")
            print(f"颌位：{result.jaw}")
            print(f"模式：{result.mode}")
            print(f"输出目录：{result.output_dir}")
            print(f"牙位编号：{result.fdi_ids}")
            print(f"清单：{result.manifest_path}")
            print(f"警告：{result.warnings}")

        return 0

    except AutoNotImplemented as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 5
    except FileNotFoundError as exc:
        print(f"错误：{exc}", file=sys.stderr)
        message = str(exc).lower()
        if "模型文件不存在" in str(exc):
            return 3
        return 2
    except FileExistsError as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 2
    except (ValidationError, ValueError) as exc:
        print(f"参数或输入错误：{exc}", file=sys.stderr)
        return 2
    except SegmentationBackendError as exc:
        print(f"分割失败：{exc}", file=sys.stderr)
        return 4
    except Exception as exc:
        print(f"未预期错误：{type(exc).__name__}: {exc}", file=sys.stderr)
        return 4


if __name__ == "__main__":
    sys.exit(main())
