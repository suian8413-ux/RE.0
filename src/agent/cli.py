
import argparse
import json
import os
import sys

from pydantic import ValidationError

from src.agent.backends.segmentation import (
    AutoLowConfidence,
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

    chat_parser = subparsers.add_parser("chat", help="交互式 Agent 对话")
    chat_parser.add_argument("--sample", default=None, help="初始 sample_id")
    chat_parser.add_argument(
        "--memory",
        default=os.path.join("data", "processed", "agent_chat", "memory.json"),
        help="对话记忆 JSON 路径")
    chat_parser.add_argument(
        "--vlm", action="store_true",
        help="使用 VLM 做路由（失败自动回退规则版）")
    chat_parser.add_argument(
        "--vlm-model", default=None,
        help="VLM 权重目录（Qwen2-VL / Qwen3-VL）；默认读 RE0_VLM_MODEL")

    subparsers.add_parser("tools", help="列出 Agent 可用工具")

    call_parser = subparsers.add_parser("call", help="调用 Agent 工具")
    call_parser.add_argument("tool", help="工具名")
    call_parser.add_argument("--args", default="{}", help="JSON 参数")
    call_parser.add_argument(
        "--confirm", action="store_true",
        help="确认执行 SAFE_ACTION 工具")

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

    if args.command == "chat":
        from src.agent.chat.agent import ChatAgent
        from src.agent.tools.project_tools import ProjectToolbox

        toolbox = ProjectToolbox()
        vlm_router = None
        if args.vlm:
            try:
                from src.agent.vlm.router import VLMRouter
                service_url = os.environ.get("RE0_VLM_URL")

                def _local():
                    if service_url:
                        from src.agent.vlm.http_client import HttpVLMClient
                        print(f"[OK] VLM 使用独立服务：{service_url}")
                        return HttpVLMClient(service_url)
                    from src.agent.vlm.qwen2vl import Qwen2VLClient
                    client = Qwen2VLClient(args.vlm_model)
                    print(f"[OK] VLM 已加载：{client.model_path}")
                    return client

                from src.agent.vlm.cloud import resolve_vlm_client
                client = resolve_vlm_client(task="chat.reply",
                                            local_factory=_local)
                vlm_router = VLMRouter(client, toolbox.registry.specs())
            except Exception as exc:  # noqa: BLE001
                print(f"[WARN] VLM 加载失败，使用规则路由：{exc}")

        agent = ChatAgent(toolbox=toolbox, memory_path=args.memory,
                          initial_sample=args.sample, vlm_router=vlm_router)
        mode = "VLM 路由" if vlm_router is not None else "规则版"
        print("=" * 55)
        print(f"  RE.0 齿科 3D 助手（{mode}）")
        print("  输入 exit/退出 结束；clear 清空记忆；sample <id> 切换病例")
        print("=" * 55)
        try:
            while True:
                try:
                    text = input("你> ").strip()
                except (EOFError, KeyboardInterrupt):
                    print()
                    break
                if not text:
                    continue
                lowered = text.lower()
                if lowered in ("exit", "quit", "退出", "再见"):
                    break
                if lowered == "clear":
                    agent.clear_memory()
                    print("RE.0> 已清空当前对话记忆。")
                    continue
                if lowered.startswith("sample "):
                    agent.set_sample(text.split(maxsplit=1)[1].strip())
                    print(f"RE.0> 当前病例已切换为 {agent.memory.current_sample}。")
                    continue
                reply = agent.respond(text)
                print(f"RE.0> {reply.text}")
        finally:
            agent.close()
        return 0

    if args.command == "tools":
        from src.agent.tools.project_tools import build_registry
        print(json.dumps(build_registry().specs(),
                         ensure_ascii=False, indent=2))
        return 0

    if args.command == "call":
        from src.agent.tools.project_tools import build_registry
        try:
            payload = json.loads(args.args)
        except json.JSONDecodeError as exc:
            print(f"参数错误：--args 不是合法 JSON：{exc}", file=sys.stderr)
            return 2
        if not isinstance(payload, dict):
            print("参数错误：--args 必须是 JSON 对象", file=sys.stderr)
            return 2
        result = build_registry().call(
            args.tool, payload, confirm=args.confirm)
        print(json.dumps(result.model_dump(mode="json"),
                         ensure_ascii=False, indent=2))
        if result.ok:
            return 0
        if result.error is not None and result.error.code == "confirmation_required":
            return 7
        return 1

    try:
        request = SegmentationRequest(
            input_path=args.input,
            jaw=args.jaw,
            mode=args.mode,
            output_dir=args.out,
            overwrite=args.overwrite,
        )
        # M4-A5：命令行参数是操作者自己敲的路径，信任来源与「模型从对话里
        # 提取的路径」不同，所以这里显式放行根外输入。Agent 侧不走这条路，
        # 它固定用 InputPolicy.for_project()，不受本开关影响。
        from src.agent.security.path_guard import InputPolicy
        result = SegmentationBackend(
            policy=InputPolicy.unrestricted_policy(label="cli")).run(request)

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
            if result.detected is not None:
                print(
                    f"自动判颌：{result.detected.jaw} "
                    f"(confidence={result.detected.jaw_confidence:.3f}, "
                    f"mode={result.detected.mode}, "
                    f"source={result.detected.mode_source})")

        return 0

    except AutoLowConfidence as exc:
        print(f"自动判颌失败：{exc}", file=sys.stderr)
        return 6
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
