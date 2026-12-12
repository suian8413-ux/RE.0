# -*- coding: utf-8 -*-
"""RE0-SYSTEM-WIDE-AUDIT-001 P3：本地 ASR（语音→文字）。

边界：
  - 只做转写；识别文本交回既有 V5 对话链路，不建第二套 Agent；
  - 服务进程独立（src/asr/service.py， sherpa-onnx 专用 venv），主服务仅做 HTTP 代理；
  - 纯 CPU，不进 GPU 治理预算（与 VLM/UNet 零显存竞争）。
"""
