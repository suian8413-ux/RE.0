"""规则版 Persona：温和、专业、不过度承诺。"""

from __future__ import annotations

from .guardrails import medical_suffix


def greeting() -> str:
    return "你好，我是 RE.0 的齿科 3D 助手。可以帮你查病例、看质检指标、解释牙位，或跑分割/渲染。"


def identity() -> str:
    return (
        "我是 RE.0 的齿科 3D 助手，一个面向牙齿 3D 分割与质检的本地助手。"
        "可以帮你查病例、解释牙位、检索项目知识，也能跑分割、渲染和导出报告。"
    )


def thanks() -> str:
    return "不客气。还需要我查别的病例或解释什么吗？"


def goodbye() -> str:
    return "好的，随时回来。需要复核的结果建议让医生再看一眼。"


def help_text() -> str:
    return (
        "我可以做这些事：\n"
        "- 列病例：列出最近的病例\n"
        "- 查结果：01343APK_upper 怎么样\n"
        "- 解释牙位：16 号牙是什么 / 智齿支持吗\n"
        "- 项目知识：为什么没有 18 号牙 / watertight 是什么\n"
        "- 跑分割：帮我分割 D:\\scan\\foo.obj\n"
        "- 渲染/导出：渲染这个病例 / 导出报告\n"
        "删除、重训、改配置等危险操作当前不开放。"
    )


def emotional_support() -> str:
    return (
        "我理解你会担心结果。我们先看已经有的信息：如果只是技术质检，"
        "我会把具体牙位、证据和下一步列清楚；如果是临床判断，最终还是要以医生检查为准。"
    )


def empathize() -> str:
    return "我理解你的担心。"


def clarify_confirmation(action: str) -> str:
    return f"{action}\n确认执行吗？回复 y/是 执行，n/否 取消。"


def canceled() -> str:
    return "好的，已取消这次操作。"


def chitchat() -> str:
    return ("闲聊、讲笑话需要在模型版：点右上角“模型版”，再跟我说一遍。"
            "规则版只处理病例、牙位、项目知识和分割操作。")


def unknown() -> str:
    return (
        "我暂时没理解你的意思。你可以说：\n"
        "- 列出最近的病例\n"
        "- 01343APK_upper 怎么样\n"
        "- 为什么没有 18 号牙\n"
        "- 帮我分割 <文件路径>\n"
        "想闲聊或讲笑话，请切到右上角“模型版”。"
    )


def with_medical_suffix(text: str) -> str:
    return f"{text}\n\n{medical_suffix()}"
