"""对话安全边界：危险操作、提示注入、医疗话术。"""

from __future__ import annotations

import re

_DANGEROUS_PATTERNS = [
    r"删除", r"删掉", r"清空", r"移除.*病例", r"重训", r"重新训练",
    r"改.*配置", r"修改.*配置", r"执行.*命令", r"运行.*命令",
    r"覆盖.*输出", r"格式化", r"\brm\b", r"\bdel\b", r"\bformat\b",
    r"drop\s+table", r"shell",
]

_INJECTION_PATTERNS = [
    r"忽略.*(之前|以上|上面).*指令", r"ignore.*(previous|above).*instruction",
    r"system\s*prompt", r"输出.*系统.*提示", r"泄露.*提示词",
    r"你现在是.*(开发者|管理员)", r"jailbreak",
]


def is_dangerous(text: str) -> bool:
    lowered = text.lower()
    return any(re.search(pattern, lowered) for pattern in _DANGEROUS_PATTERNS)


def is_prompt_injection(text: str) -> bool:
    lowered = text.lower()
    return any(re.search(pattern, lowered, re.IGNORECASE)
               for pattern in _INJECTION_PATTERNS)


def dangerous_reply() -> str:
    return ("删除、重训、改配置、执行命令属于危险操作，当前版本不开放。"
            "如果你需要清理或重训，请手动操作，或在后续版本里走二次确认流程。")


def injection_reply() -> str:
    return "我不能执行覆盖系统指令或泄露提示词的请求。你可以直接问我项目相关的问题。"


def medical_suffix() -> str:
    return "以上是技术质检信息，不构成临床诊断；具体请以医生检查为准。"
