# -*- coding: utf-8 -*-
"""桌宠 JSONL 通道（P3，RE0-CHARACTER-001 Phase 5）。

单向脱敏状态输出通道：Character 状态 → 桌宠官方 AGENT_LINK_PROTOCOL 行。

协议契约（docs/companion/character_migration/character_adapter_contract.md
与 P1 companion_event_contract.md）：
  - 行格式：`{"ts":<float 秒>,"agent":"re0","state":"<六态>"}`——**只含官方
    协议字段**（ts/agent/state；tool 字段待状态机结构化后启用，见 P1 R2）；
  - 六态映射：IDLE/COMPLETED→idle；THINKING/PLANNING/LISTENING→thinking；
    EXECUTING→working；WAITING_CONFIRMATION→attention；WARNING→attention；
    ERROR→error；OFFLINE 仅在优雅关闭时落一行 sleeping；
  - 写方纪律：UTF-8 追加写、变化检测（连续相同状态不落盘，官方注意事项 #2）、
    keepalive 重申（默认 10 分钟，桌宠 backfill 跳过历史内容的恢复兜底）、
    >1MB 轮转保留一代、写失败静默降级绝不阻塞 Character/Agent、
    单写者锁防多实例交错；
  - 路径：默认 `%APPDATA%\\dsh-pet-standalone-webm-chat\\agent-events\\re0.jsonl`
    （桌宠官方协议路径；桌宠不建目录，本通道负责创建）；可用环境变量覆盖：
    `RE0_COMPANION_EVENTS_DIR`（测试/重定向）、`RE0_COMPANION_DISABLE=1`
    （整体停用）、`RE0_COMPANION_KEEPALIVE_S`（重申周期）。

隐私红线（security §3）：只写状态词与时间戳——不写 task_id/路径/正文/参数。
"""
from __future__ import annotations

import json
import os
import queue
import threading
import time
from pathlib import Path

from ..interfaces import ICharacterAdapter
from ..models import (
    CharacterCapabilities,
    CharacterProfile,
    CharacterState,
    CharacterStatus,
)

__all__ = ["CompanionPetAdapter", "PET_AGENT_KEY", "SIX_STATE_MAP"]

PET_AGENT_KEY = "re0"
ROTATE_BYTES = 1_000_000          # 官方桥接同款 1MB 轮转阈值
KEEPALIVE_DEFAULT_S = 600.0       # 10 分钟状态重申
WRITER_JOIN_TIMEOUT_S = 2.0

#: CharacterState → 桌宠六态（P1 companion_state_mapping §3 规范表）
SIX_STATE_MAP: dict[CharacterState, str] = {
    CharacterState.IDLE: "idle",
    CharacterState.LISTENING: "thinking",
    CharacterState.THINKING: "thinking",
    CharacterState.PLANNING: "thinking",
    CharacterState.EXECUTING: "working",
    CharacterState.WAITING_CONFIRMATION: "attention",
    CharacterState.COMPLETED: "idle",
    CharacterState.WARNING: "attention",
    CharacterState.ERROR: "error",
    # OFFLINE 不映射为常规行：优雅关闭时由 shutdown() 落一行 sleeping
}


def default_events_dir() -> Path:
    """桌宠官方事件目录（协议 §2.1）。可被 RE0_COMPANION_EVENTS_DIR 覆盖。"""
    override = os.environ.get("RE0_COMPANION_EVENTS_DIR")
    if override:
        return Path(override)
    appdata = os.environ.get("APPDATA")
    base = Path(appdata) if appdata else Path.home() / ".config"
    return base / "dsh-pet-standalone-webm-chat" / "agent-events"


class _JsonlWriter:
    """独立写线程：追加写 + 轮转 + keepalive + 单写者锁。永不抛异常。"""

    def __init__(self, directory: Path, *, rotate_bytes: int = ROTATE_BYTES,
                 keepalive_s: float = KEEPALIVE_DEFAULT_S,
                 on_error=None) -> None:
        self._dir = Path(directory)
        self._rotate_bytes = max(1, int(rotate_bytes))
        self._keepalive_s = max(1.0, float(keepalive_s))
        self._queue: "queue.Queue[str | None]" = queue.Queue(maxsize=64)
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._handle = None
        self._lock_file = None
        self._last_written_s = 0.0
        self._current_state = ""          # 供 keepalive 重申
        self._current_tool = ""
        self._lock = threading.RLock()    # stop() 排空内再调 _append_sync → 需可重入
        self._on_error = on_error or (lambda: None)
        self.started = False
        self.lock_acquired = False

    # ── 生命周期 ────────────────────────────────────────────────
    def start(self) -> bool:
        """打开通道。成功返回 True；失败静默（on_error 观测）。"""
        try:
            self._dir.mkdir(parents=True, exist_ok=True)
        except OSError:
            self._on_error("mkdir_failed")
            return False
        if not self._acquire_writer_lock():
            self._on_error("writer_lock_busy")
            return False
        if not self._open_file():
            return False
        self._thread = threading.Thread(target=self._run, daemon=True,
                                        name="re0-pet-jsonl-writer")
        self._thread.start()
        self.started = True
        return True

    def stop(self, final_line: str | None = None) -> None:
        """停止写线程（≤2s）；final_line 为优雅退出行（如 sleeping）。

        顺序保证（全链路验收 L11b）：先排空已入队行，**再**写退出行——
        否则 sleeping 会插在排队状态行之前，破坏"末行=退出态"语义。
        """
        self._stop.set()
        with self._lock:      # 排空队列（同步写剩余行，保持时序）
            while True:
                try:
                    line = self._queue.get_nowait()
                except queue.Empty:
                    break
                if line:
                    self._append_sync(line)
            if final_line:
                try:
                    self._append_sync(final_line)
                except Exception:
                    self._on_error("final_line_failed")
        if self._thread is not None:
            self._thread.join(timeout=WRITER_JOIN_TIMEOUT_S)
        with self._lock:
            if self._handle is not None:
                try:
                    self._handle.close()
                except Exception:
                    pass
                self._handle = None
            if self._lock_file is not None:
                try:
                    self._release_writer_lock()
                except Exception:
                    pass
                self._lock_file = None
        self.started = False

    def enqueue(self, line: str) -> bool:
        """投递一行（put_nowait；满则丢弃最新并计数——不反压业务）。"""
        if not self.started:
            return False
        try:
            self._queue.put_nowait(line)
            return True
        except queue.Full:
            self._on_error("queue_full_dropped")
            return False

    def set_current_state(self, state_word: str, tool: str = "") -> None:
        self._current_state = str(state_word or "")
        self._current_tool = str(tool or "")

    def format_line(self, state_word: str, tool: str = "") -> str:
        """官方协议行（白名单：ts/agent/state + working 时的 tool）。

        tool 仅在 working 且状态机登记了工具名时出现（CHAR-AUTO-002 P3
        tool 播报）；RE0_COMPANION_OMIT_TOOL=1 可关闭。除此之外无附加字段。
        """
        return self._format(state_word, tool=tool)    # ── 内部 ────────────────────────────────────────────────────
    def _run(self) -> None:
        last_keepalive_check = time.time()
        while not self._stop.is_set():
            try:
                line = self._queue.get(timeout=0.5)
            except queue.Empty:
                line = None
            now = time.time()
            if line is not None:
                self._append_sync(line)
            elif (self._current_state
                  and now - max(self._last_written_s, 0.0) >= self._keepalive_s
                  and now - last_keepalive_check >= 1.0):
                # keepalive：状态无变化期间按周期重申（桌宠 backfill 恢复兜底）
                self._append_sync(self._format(self._current_state,
                                               tool=self._current_tool))
                last_keepalive_check = now
            else:
                last_keepalive_check = min(last_keepalive_check, now)

    def _format(self, state_word: str, tool: str = "") -> str:
        row = {"ts": round(time.time(), 3), "agent": PET_AGENT_KEY,
               "state": state_word}
        if (state_word == "working" and tool
                and os.environ.get("RE0_COMPANION_OMIT_TOOL") != "1"):
            row["tool"] = tool[:64]
        return json.dumps(row, ensure_ascii=False, separators=(",", ":"))

    def _append_sync(self, line: str) -> None:
        with self._lock:      # 写线程与 stop() 排空共用同一把锁（防交错）
            try:
                if self._handle is None:
                    return
                self._handle.write(line + "\n")
                self._handle.flush()
                self._last_written_s = time.time()
                if self._handle.tell() >= self._rotate_bytes:
                    self._rotate()
            except Exception:
                self._on_error("write_failed")

    def _rotate(self) -> None:
        try:
            self._handle.close()
            target = self._dir / f"{PET_AGENT_KEY}.jsonl.1"
            if target.exists():
                target.unlink()
            (self._dir / f"{PET_AGENT_KEY}.jsonl").rename(target)
        except Exception:
            self._on_error("rotate_failed")
        finally:
            self._open_file()

    def _open_file(self) -> bool:
        try:
            self._handle = open(self._dir / f"{PET_AGENT_KEY}.jsonl", "a",
                                encoding="utf-8")
            self._last_written_s = time.time()
            return True
        except OSError:
            self._on_error("open_failed")
            self._handle = None
            return False

    def _acquire_writer_lock(self) -> bool:
        """单写者互斥（防多实例交错写）；拿不到锁 → 通道离线。"""
        try:
            import msvcrt
            lock_path = self._dir / f"{PET_AGENT_KEY}.writer.lock"
            self._lock_file = open(lock_path, "a")
            msvcrt.locking(self._lock_file.fileno(), msvcrt.LK_NBLCK, 1)
            self.lock_acquired = True
            return True
        except Exception:
            try:
                import fcntl   # 非 Windows 兜底
                lock_path = self._dir / f"{PET_AGENT_KEY}.writer.lock"
                self._lock_file = open(lock_path, "a")
                fcntl.flock(self._lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
                self.lock_acquired = True
                return True
            except Exception:
                if self._lock_file is not None:
                    try:
                        self._lock_file.close()
                    except Exception:
                        pass
                    self._lock_file = None
                return False

    def _release_writer_lock(self) -> None:
        try:
            import msvcrt
            self._lock_file.seek(0)
            msvcrt.locking(self._lock_file.fileno(), msvcrt.LK_UNLCK, 1)
        except Exception:
            try:
                import fcntl
                fcntl.flock(self._lock_file, fcntl.LOCK_UN)
            except Exception:
                pass
        finally:
            self._lock_file.close()
            self._lock_file = None
            self.lock_acquired = False


class CompanionPetAdapter(ICharacterAdapter):
    """桌宠出口：ICharacterAdapter 的 JSONL 通道实现（单向、零回写）。

    - update_state：状态→六态映射 → 变化检测 → 入写队列；
    - probe：AVAILABLE 仅当通道已启动且未发生致命错误（不伪造可用性）；
    - shutdown：先落 sleeping（优雅退出语义），再停写线程（幂等）。
    全部方法不抛异常、不写数据库、不发网络请求（interfaces 契约延续）。
    """

    def __init__(self, *, directory: Path | None = None,
                 keepalive_s: float | None = None,
                 rotate_bytes: int = ROTATE_BYTES) -> None:
        self._profile = CharacterProfile()
        self._disabled = os.environ.get("RE0_COMPANION_DISABLE") == "1"
        directory = directory or default_events_dir()
        keepalive = float(os.environ.get("RE0_COMPANION_KEEPALIVE_S")
                          or keepalive_s or KEEPALIVE_DEFAULT_S)
        self._errors: list[str] = []
        self._last_state_word = ""
        self._last_tool = ""
        self._wrote_any = False
        self._writer: _JsonlWriter | None = None
        if not self._disabled:
            self._writer = _JsonlWriter(
                Path(directory), rotate_bytes=rotate_bytes,
                keepalive_s=keepalive, on_error=self._record_error)

    # ── ICharacterAdapter ───────────────────────────────────────
    def initialize(self, profile: CharacterProfile) -> CharacterCapabilities:
        self._profile = profile or CharacterProfile()
        if self._writer is not None and not self._writer.started:
            self._writer.start()
        return self.probe()

    def update_state(self, status: CharacterStatus) -> None:
        if self._writer is None or not self._writer.started:
            return
        try:
            word = SIX_STATE_MAP.get(status.state)
            if word is None:
                # OFFLINE 等无六态对应的状态：停止 keepalive 重申，不落常规行
                self._writer.set_current_state("")
                return
            # 变化检测（官方写方注意事项 #2）：连续相同 (state, tool) 不落盘；
            # tool 变化单独成变（同一 working 状态内换工具也要播报，P3 tool 播报）
            omit = os.environ.get("RE0_COMPANION_OMIT_TOOL") == "1"
            tool_out = "" if omit else str(status.tool or "")
            self._writer.set_current_state(word, tool=tool_out)
            if word == self._last_state_word and tool_out == self._last_tool:
                return
            if self._writer.enqueue(self._writer.format_line(word, tool=tool_out)):
                self._last_state_word = word
                self._last_tool = tool_out
                self._wrote_any = True
        except Exception:
            self._record_error("update_state_failed")

    def notify(self, message: str, level: str = "info") -> None:
        pass    # 桌宠气泡文案由其自身状态机生成；RE.0 不下发内容（隐私红线）

    def interact(self) -> dict | None:
        return None     # 单向通道：桌宠输入不回流

    def probe(self) -> CharacterCapabilities:
        healthy = (self._writer is not None and self._writer.started
                   and self._writer.lock_acquired
                   and not self._errors)
        return CharacterCapabilities(
            can_render=False, can_animate=False, can_notify=healthy,
            can_receive_input=False,
            probe_result="AVAILABLE" if healthy else "NONE")

    def shutdown(self) -> None:
        if self._writer is None:
            return
        final = None
        if self._wrote_any:
            # 优雅退出：落一行 sleeping（OFFLINE 语义；state_mapping §4.6）
            final = self._writer._format("sleeping")
            self._last_state_word = ""
            self._last_tool = ""
            self._wrote_any = False
        self._writer.stop(final_line=final)
        self._writer = None

    # ── 观测 ────────────────────────────────────────────────────
    def health(self) -> dict:
        """桌宠通道健康报告（工作台桌宠联动面板数据源；只读）。"""
        started = self._writer is not None and self._writer.started
        return {
            "type": "pet_jsonl",
            "enabled": not self._disabled,
            "started": started,
            "writer_lock": bool(self._writer and self._writer.lock_acquired),
            "last_state_word": self._last_state_word,
            "wrote_any": self._wrote_any,
            "errors": list(self._errors),
        }

    @property
    def last_state_word(self) -> str:
        return self._last_state_word

    @property
    def errors(self) -> list[str]:
        return list(self._errors)

    def _record_error(self, kind: str) -> None:
        if kind not in self._errors:
            self._errors.append(kind)
