# VLM 从 2B 升级到更大模型的可行性评估（修订版）

日期：2026-11-04（当日第三次修订）
评估对象：`src/agent/vlm/qwen2vl.py` + `scripts/vlm_service.py`（Qwen2-VL-2B-Instruct）

> **修订说明**：
> 1. 初版把 PyTorch 的 CUDA 分配口径当成通用结论，误判"8B bf16 装不下"。实测证实
>    Ollama/llama.cpp 会自动分层 offload 到系统内存，权重大于显存照样能加载。
> 2. 本次修订：先前建议的 `qwen3-vl:8b` / `qwen3-vl:4b` 默认标签**指向 thinking 版本**，
>    不适用于要求"只输出 JSON"的 Router，必须改用 `-instruct` 标签。见第十一节。
> 3. **用户已选定路径 A**（保持 transformers 现役架构、NF4 量化上 Qwen3-VL-4B）。
>    代码已实现并通过全量回归，落地记录见第十三节。下面各节的选型分析保留作依据。
> 4. **权重已下载并完成实测验证**（Qwen3-VL-4B-Instruct，8.28 GB，来自 ModelScope）。
>    A/B 结果见第十四节与 `docs/notes/vlm_4b_validation_results.json`。
> 5. **4B 已设为默认模型，样本级分辨率限制已放开**（第十五节）。
>    现在不设任何环境变量即自动使用 4B-NF4 + 原图输入。

## 结论先行

**能塞下更大的模型，但要借鉴的是"整个后端"，不是"一个 offload 技巧"。**

| 路径 | 超显存时的行为 | 实测代价 |
|---|---|---|
| 现役 PyTorch / transformers | CUDA 直接分配 → OOM；`device_map="auto"` 可 offload，但极慢 | 2B 仅 29% 权重在 CPU → **图像 QC 慢 10 倍** |
| Ollama / llama.cpp | 自动按层 offload 到 RAM，不报错 | 14B（35% 在 CPU）→ **11 tok/s，可用** |

推荐落点现改为 **`qwen3-vl:4b-instruct`（3.3 GB，100% GPU）**：显存余量约 3 GB、
权重字节比现役 2B-bf16 还少、且能放开图片分辨率上限（对看图 QC 可能比换更大模型更实在）。
8B-Q4 作为质量上限备选；再往上只能进离线档，不能进同步聊天路径。详见第十一节。

---

## 一、本机实测配置

| 项目 | 实测值 |
|---|---|
| GPU | RTX 5060 Laptop，**7.96 GB** 显存，sm_120 (12,0)，75 W，WDDM |
| 显存现状 | 空闲时桌面常驻 0.3–0.65 GB，可用约 7.3–7.5 GB |
| CPU | i7-14650HX，16C/24T |
| 内存 | 31.7 GB DDR5-5600（2×16）；空闲约 14 GB 可腾给模型 |
| 磁盘 | D: 481 GB 可用 |
| 软件 | torch 2.11.0+cu128 / transformers 5.20.2 / accelerate 1.15.0 / Ollama 0.40.14；bitsandbytes 未装（官方 Windows cu128 wheel 已含 sm_120，可装） |

### 现役 2B 基线（实测，全 GPU）

```
加载 6.6 s，显存 4.11 GB
router 文本   27 in / 64 out → 1.61 s
QC 图像 512² 376 in / 64 out → 5.26 s（prefill 0.59 s，decode 13.5 tok/s）
QC 图像原图 1237 in / 64 out → 5.38 s（prefill 0.94 s，decode 14.2 tok/s）
```

## 二、关键实测：14B 为什么"没问题"

机型内已有 `MrScratchcat22/IQuest-Coder-V1:14b`（14.4B / Q4_K_M / 8.8 GB / 纯文本 llama）。

```
ollama ps：PROCESSOR = 35% CPU / 65% GPU（num_ctx 4096）
                     = 38% CPU / 62% GPU（num_ctx 8192）
热态生成： 60 tok / 5.4 s = 11.1 tok/s（两轮一致）
显存：     6455 MiB / 8151 MiB
进程内存： llama-server 占 3.6 GB 系统 RAM
```

**机制**：llama.cpp 按层切分，装不下的层留在 RAM，通过 mmap + 预取与 GPU 计算重叠。
所以"8.8 GB 权重 > 8 GB 显存"并不构成失败，只是速度从全 GPU 的 ~20 tok/s 降到 11 tok/s。

补充：强行 `num_gpu=99`（禁止 offload）反而降到 ~1 tok/s 或加载失败，说明 offload 是必经之路。

## 三、关键实测：PyTorch 路径照搬 offload 会怎样

用现役 2B 人为限制 `max_memory={0:"3GiB","cpu":"10GiB"}`，模拟"大模型挤不下"：

```
device_map：GPU 17 个模块 / CPU 16 个模块（language_model.layers.14~）
显存 2.90 GB（约 1.2 GB、29% 权重在 CPU）
model.visual 仍在 GPU（视觉塔没被拆走）
```

| 场景 | 全 GPU | 强制 offload | 倍数 |
|---|---:|---:|---:|
| router 文本（64 tok） | 1.61 s | 12.50 s | **7.8×** |
| QC 图像 512²（64 tok） | 5.26 s | 53.55 s | **10.2×** |
| QC 图像原图（64 tok） | 5.38 s | 52.94 s | **9.8×** |
| 图像 decode | 13.5 tok/s | **1.2 tok/s** | 11× |
| 图像 prefill | 0.59 s | 0.81 s | 1.4× |
| 原图 prefill | 0.94 s | 1.75 s | 1.9× |

**对比极其说明问题**：同样是 ~30% 权重在 CPU，
llama.cpp 的 14B 跑 11 tok/s，transformers/accelerate 的 2B 只跑 1.2 tok/s，
**更小的模型、更少的 offload，却慢了 9 倍**。

原因：accelerate 的 dispatch hook 是逐层同步搬运、无预取无流水线，且 bf16 未量化；
decode 每出一个 token 都要重搬一遍整层权重，惩罚被逐 token 放大。
VLM 还额外吃亏：视觉 token 300–1200，prefill 也涨 1.4–1.9 倍。

换算到项目实际（单牙 QC 输出 512 token）：

| 情形 | 单牙 | 13 颗牙 |
|---|---:|---:|
| 2B 全 GPU（现状） | ~38 s | ~8 min |
| PyTorch offload | **~7 min** | **~90 min** |
| llama.cpp offload（按 11 tok/s） | ~47 s | ~10 min |

**结论：不要在 `qwen2vl.py` 上做 `device_map="auto"` 硬塞大模型。**
要塞大模型有两条正路：换成 Ollama/llama.cpp 后端，或用 NF4 量化把权重压进显存
（见第十二节路径 A）。「换模型」与「换后端」是两个独立决策。

## 四、显存账（修正版）

| 方案 | 权重 | 合计(含KV/激活) | 判定 |
|---|---:|---:|---|
| 现役 2B bf16 | 4.1 GB | 4.4 GB | 100% GPU，宽松 |
| 4B Q4_K_M | 3.3 GB | 4.2 GB | 100% GPU，**比现在还省** |
| 8B Q4_K_M | 6.2 GB | ~7.0 GB | 100% GPU（推荐） |
| 14B Q4（实测） | 8.8 GB | ~10 GB | 65% GPU / 35% CPU，11 tok/s |
| 8B Q8_0 | 9.9 GB | ~10.5 GB | 可跑，~75% GPU，8–10 tok/s |
| 8B bf16 | 18 GB | ~19 GB | 可加载，大量 offload，2–4 tok/s，**不实用** |
| 32B Q4 | 20 GB | ~21 GB | 物理天花板，3–5 tok/s，会拖垮系统 |

"装不下"只适用于 PyTorch 的 CUDA 直接分配；在 Ollama 下应改写为"GPU 占比多少 / tok/s 多少"。
8B-Q4 即便被 WDDM 挤掉一点，也只会 offload 最后几层，不会失败。

### 分级表（Ollama 路径，实测 + 外推）

| 模型 | 权重 | GPU 占比 | tok/s | 定位 |
|---|---:|---:|---:|---|
| 4B Q4 | 3.3 GB | 100% | 22–26 | 实时 Router / 聊天 |
| 8B Q4 | 6.2 GB | 100% | 13–16 | QC 主力 |
| 8B Q8 | 9.9 GB | ~75% | 8–10 | 精度换速度 |
| 14B Q4 | 8.8 GB | 65% | 11（实测） | 参考基线 |
| 8B bf16 | 18 GB | ~40% | 2–4 | 不实用 |
| 32B Q4 | 20 GB | ~35% | 3–5 | 仅离线实验 |

decode 受显存带宽约束，与权重字节数近似成反比；4bit 把 8B 压回 2B-bf16 同一量级，
所以 **8B-Q4 出词速度不会明显变慢**，代价主要在 prefill（算力约 4 倍，图像首字 0.5→2 s）。

## 五、项目里怎么落地：双档架构

**实时档（必须 100% GPU）**：Router、聊天、样本级分析。
用 4B-Q4 或 8B-Q4，单次 1–3 s，禁止任何 CPU offload。

**离线档（允许 offload 更大模型）**：批量 QC、报告润色、SFT 数据生成。
走任务队列 + 结果缓存，**不进同步聊天路径**。
项目已有现成机制可直接复用：`evaluator.py::analyze_sample()` 用
`metrics_sha256` + `image_sha256` 缓存 `sample_analysis.json`，
慢模型重复跑同一病例时能直接命中缓存，天然适合离线档。

**不要做双模型常驻**：2B(4.1) + 8B(6.2) = 10.3 GB，装不下；切模型要 5–15 s。
统一用一个模型，靠任务分级区分用途。

## 六、代码改造量（很小）

`HttpVLMClient` 已隔离模型，`/generate` 契约不变即可零改动接入：

1. `scripts/vlm_service.py` 增加 `--backend {transformers,ollama}`；
2. `ollama` 后端把 `messages`（含 base64 图片）转成 `/api/chat`，`format=json` 走结构化输出；
3. 从 `ollama ps` 或 `/api/ps` 读 GPU 占比，**发现 offload > 0 就告警**（比超时更早发现问题）；
4. 超时与降级：单次 > 90 s → 回落 2B；
5. `RE0_VLM_MODEL` → `RE0_VLM_BACKEND` + `RE0_VLM_TAG`。

## 七、验收方案

**基线**：`output/01343APK_upper_tooltest` 的 13 颗牙（已有 `collage_diag.png` +
`metrics.json` + 现役 `qc_report.json`），固定同一批 prompt。

**指标**：JSON 一次合法率、validator 驳回率、缺陷漏报/误报、延迟 p50/p95、峰值显存、`ollama ps` 的 GPU 占比。

| 门槛 | 值 |
|---|---|
| JSON 一次合法率 | ≥ 2B 基线 |
| 误报缺陷数 | 下降 ≥ 30% |
| 单牙 p95 | ≤ 90 s |
| GPU 占比 | 100%（实时档） |
| 13 颗牙批量 | 无 OOM、无热降频崩溃 |

## 八、风险与边界

1. **4bit 对细粒度视觉的损失**：QC 要判断沟壑、裂纹、粗糙度，恰好是量化最敏感处。
   "指标是事实来源 + validator 兜底"必须保留。
2. **75 W 功耗墙**：连续跑 10 分钟以上会降频，p95 比单颗测试差 20–30%。
3. **RAM 不是无限的**：31.7 GB 中实际能腾给模型约 12–16 GB，
   加上 7.3 GB 显存，权重上限约 20–21 GB；32B-Q4 已是天花板且会拖垮系统。
4. **微调**：8B QLoRA 在 8 GB 上做不了。云端租 24 GB 卡训 LoRA → 量化 GGUF → 本地推理。
5. **患者数据合规**：云 API 会把 CBCT 渲染图传出本机，不作为主路径。

## 九、注意：分割 U-Net 不是同一回事

`models/finetuned/*_unet_best.pth` 各 22 MB、`jaw_classifier` 1.2 MB，
它们的瓶颈是**训练时的激活显存**（batch × channels × 128³ 体素 + 反向传播中间量），
不是权重体积。CPU offload 对训练几乎无帮助，放大模型要靠梯度检查点、AMP、
减小 batch 或 patch-based 训练。本文的"塞更大模型"只对 **VLM 推理权重** 成立。

## 十、如果确实要 8B bf16 全速

需要 ≥ 20 GB 显存（RTX 4090 / 5090 / 云 A10 24G / L4）才能 100% GPU。
本机 8 GB 上 bf16 的 8B 可以靠 offload 加载，但 2–4 tok/s 没有实用价值。
**"能不能加载"和"能不能用"必须分开判断。**

---

### 附：实验方法（可复现）

- 2B 基准 / offload 实验：`D:\RE.0_vlm_spike\.venv\Scripts\python.exe` +
  `Qwen2VLForConditionalGeneration.from_pretrained(device_map="auto", max_memory=...)`，
  用 `max_new_tokens=1` 与 `64` 的时间差分离 prefill / decode。
- 14B 实测：`curl http://127.0.0.1:11434/api/generate`（`stream:false`，
  读 `eval_count` / `eval_duration`），配 `ollama ps`、`nvidia-smi`、进程内存采样。
- 临时脚本位于系统临时目录，未改动项目源码。

---

## 十一、追加评估：换成 4B（当前推荐落点）

### 11.1 模型构成（`qwen3-vl:4b-instruct`，ID 84f7ed8042fa）

| 组件 | 参数 | 量化 | 体积 |
|---|---|---|---|
| 语言模型 | 4.02B | Q4_K_M | 2.5 GB |
| 视觉投影 projector | 415M | – | 839 MB |
| 合计 | ~4.4B | | **3.3 GB** |

要求 Ollama ≥ 0.12.7，本机 0.40.14 满足；原生 256K 上下文。

### 11.2 必须先纠正：默认标签是 thinking 版

Ollama tags 页的 digest 对照：

| 标签 | digest | 实际版本 |
|---|---|---|
| `qwen3-vl:4b` | a1b29c246319 | **4b-thinking** |
| `qwen3-vl:4b-instruct` | 84f7ed8042fa | instruct |
| `qwen3-vl:8b` | 9cf69da2b16d | **8b-thinking** |
| `qwen3-vl:8b-instruct` | 70e58e37beb1 | instruct |

**用默认标签会拉到 thinking 模型**。本机那个 14B 就是 thinking 模型，实测
`num_predict=80` 时 `response` 完全为空、内容全在 `thinking` 字段、`done_reason=length`。
项目 Router 的硬要求是"只输出一个 JSON 对象"且 1–2 s 响应，thinking 会先吐几百 token
思考再作答，还会与 `format=json` 冲突。

```bash
ollama pull qwen3-vl:4b-instruct     # 推荐
ollama pull qwen3-vl:8b-instruct     # 质量上限备选
```

### 11.3 视觉分辨率预算（现役 2B 实测，全 GPU，带预热）

| max_pixels | 视觉+文本 token | prefill | 64 tok 总耗时 | 峰值显存 |
|---|---:|---:|---:|---:|
| 256² | 125 | 0.13 s | 3.79 s | 4.16 GB |
| **512²（项目现状）** | **376** | 0.19 s | 3.98 s | 4.21 GB |
| 768² | 778 | 0.49 s | 4.07 s | 4.28 GB |
| 原图 1536×578 | 1237 | 0.94 s | 4.36 s | 4.42 GB |

**关键**：从 512² 放开到原图，视觉信息量 ×3.3，代价只有 +0.75 s prefill、
+0.21 GB 显存。项目 `evaluator.py` 里为"显著加快 prefill"而设的 512px 上限，
实测只省不到 1 秒，却可能丢掉沟壑/裂纹/粗糙度判断所需的细节——
day8 文档已把"细粒度粗糙度仍不可靠"列为已知限制。这个取舍需要重新审视。

推到 8B：全 GPU 已占约 7.0–7.3 GB，余量 0.2–0.5 GB；开原图还要额外
~0.2 GB 激活 + 更长 KV cache（1237 vs 376 token 约多 0.13 GB），**大概率触发 offload**。
所以 8B 基本被迫锁死 512²；4B 余量 3 GB，放开原图毫无压力。

### 11.4 为什么 4B 比 8B 更适合这个项目

| 维度 | 4B-instruct | 8B-instruct |
|---|---|---|
| 权重 | 3.3 GB | 6.2 GB |
| 显存余量 | ~3 GB，100% GPU | 0.2–0.5 GB，可能 offload |
| 图片输入 | 可用原图 1237 token | 基本锁 512² 376 token |
| decode（估） | 18–25 tok/s | 13–16 tok/s |
| Router 延迟 | 最短 | 2–3 s |
| 复杂规则 / 推理 | 明显强于 2B | 更强 |

对 **Router**（纯文本、JSON 合法性、指令遵循）：4B 已能覆盖 day8 记录的 2B 痛点
（"为什么没有18号牙"误判 clarify、把规则复述进字符串导致 JSON 不合法），不需要 8B。

对 **QC**（看图 + 10 余条硬规则）：效果约等于"模型能力 × 视觉输入信息量"。
4B 是"中等模型 + 完整视觉输入"，8B 是"更强模型 + 缩水 3.3 倍的视觉输入"。
看图质检场景下前者未必吃亏，且更快、更稳。

**结论：先上 `qwen3-vl:4b-instruct`，并同时放开图片分辨率上限做 A/B。**
若实测 4B 在复杂规则遵守上仍不达标，再考虑 8B-instruct（但需接受 512² 限制与更慢速度）。

### 11.5 实施清单

1. `ollama pull qwen3-vl:4b-instruct`（3.3 GB；之前中断的 8B 分片保留不动）。
2. `scripts/vlm_service.py` 加 `--backend ollama`，`/generate` 契约不变。
3. **Ollama 没有 `max_pixels` 参数**：现役代码通过 processor 传 `max_pixels`，
   走 Ollama 后要在客户端把图片 resize 再 base64 传入，或干脆不缩放让 Ollama 处理；
   这是接入时最容易漏的一处。
4. 保留 `qwen2vl.py`（transformers 路径）作为 fallback，不删。
5. 降级链：4B 超时/异常 → 2B；`ollama ps` 出现 offload → 告警。
6. 验收指标同第七节，额外增加一组 **512² vs 原图** 对照，验证放开分辨率的收益。

---

## 十二、追加：是否必须 Ollama？是否会调用 CPU / 内存？

### 12.1 现役链路里根本没有 Ollama

```
run.py（主服务 .venv）
 ├─ start_vlm_service() 拉起 scripts/vlm_service.py（spike venv，127.0.0.1:8010）
 │    └─ Qwen2VLClient → transformers → CUDA     ← 项目自己的服务，无 Ollama
 └─ HttpVLMClient 通过 RE0_VLM_URL 调 8010
```

`run.py:54` 的 `start_vlm_service()` 负责拉起子进程、`/health` 探活、120 s 超时后
回退规则版。**8010 是项目自己的 HTTP 端口，Ollama 用的是 11434，两者无关。**
所以"之前的 2B 没有经过 Ollama"是对的。

### 12.2 三条路径都可以不 offload

本地核查：`transformers 5.20.2` 已支持 `Qwen3VLForConditionalGeneration` 与
`BitsAndBytesConfig`。bitsandbytes 虽未安装，但官方 Windows cu128 wheel 自 v0.45.3
起已编译 sm_120（HF 安装文档列出 `sm70…sm100, sm120`），本机 torch 2.11.0+cu128
正好对应，此前"Windows + sm_120 的 4bit 内核不稳定"的说法已过时。

| | 路径 0 最保守 | 路径 A 保持架构上 4B | 路径 B 换后端上 4B |
|---|---|---|---|
| 模型 | Qwen3-VL-2B bf16 | Qwen3-VL-4B NF4 | Qwen3-VL-4B Q4 GGUF |
| 后端 | transformers（现役） | transformers（现役） | Ollama |
| 权重 / 显存 | 4.3 / ~4.5 GB | 8.9 GB 磁盘、~3.5 GB 显存 | 3.3 / ~4.2 GB |
| 新依赖 | 无 | bitsandbytes | 无（已装） |
| 代码改动 | 换类名 + 权重路径 | 类名 + BitsAndBytesConfig | 加 backend 适配层 |
| 是否 offload | 否 | 否 | 否 |
| 主要风险 | 参数量没涨 | 需验证 bnb native 库加载；视觉塔建议跳过量化 | 无 `max_pixels` 参数 |

Qwen3-VL-4B bf16 = **8.88 GB > 7.96 GB**，直接加载必 OOM；路径 A 靠加载时
NF4 实时量化解决（磁盘需 8.9 GB，显存只需约 3.5 GB）。

### 12.3 "会不会调用内存和 CPU"要分三层

实测（现役 2B 全 GPU，psutil + CUDA event）：

```
进程启动 RAM          605 MB
模型加载后 RAM        830 MB   | 显存 4.11 GB
首次生成后 RAM       1802 MB   （KV cache / 工作缓冲 / 图片预处理）
之后连续 3 次生成     1802 → 1802 MB，不再增长
GPU 时间 ≈ 墙钟时间（稳定态 2.76 s / 64 tok）
CPU 时间占墙钟 ~90%  （WDDM 同步忙等 + 每 token Python 调度）
```

1. **权重推理层**：4B-Q4 的 3.3 GB 全在显存，不需要 CPU 做矩阵乘，
   不会像 14B 那样 35% 层跑 CPU。这才是"不调用 CPU"的真正含义。
2. **必然参与的 CPU / RAM**：加载时权重文件经内存页缓存；每次请求的图片解码、
   resize、tokenize、chat template；服务进程自身；WDDM 下的同步等待。
   任何方案都省不掉，且 CPU 占用高 ≠ 推理慢（GPU 时间≈墙钟可证）。
3. **真 offload 才是问题**：RAM 常驻权重 + 每 token PCIe 搬运，
   速度从 13.5 掉到 1.2 tok/s（见第三节）。

判据：`nvidia-smi` 显存 ≈ 权重大小、`ollama ps` 显示 100% GPU、
推理期间进程 RAM 不再增长。Windows 任务管理器里的"共享 GPU 内存"是
WDDM 预留，不代表真在 CPU 上计算。

### 12.4 建议

若目标是"尽量别动现役架构"，**路径 0 最省事**：把 `qwen2vl.py` 的
`Qwen2VLForConditionalGeneration` 换成 `Qwen3VLForConditionalGeneration`、
权重换成 Qwen3-VL-2B-Instruct，`vlm_service.py` 一行不用改，就能拿到 Qwen3
代际红利且不引入任何新依赖。

要真正涨到 4B，路径 A 与 B 二选一：A 改动更小但需安装并验证 bnb；
B 权重现成、最稳，但要多加一层 HTTP 适配。两条都不会触发 CPU offload。

---

## 十三、路径 A 落地记录（已实现，2026-11-04）

### 13.1 设计原则

1. **HTTP 契约零改动**：`/generate` 请求/响应字段不变，`HttpVLMClient` 一行未改。
2. **现役 2B 默认行为完全不变**：`auto` 阈值 6 GiB，2B 权重 4.11 GB 不会量化；
   不设任何环境变量时的加载路径与改造前一致。
3. **换模型只靠环境变量**，不改代码；失败仍由 `run.py` 回退规则版。

### 13.2 改动文件

| 文件 | 改动 |
|---|---|
| `src/agent/vlm/qwen2vl.py` | 重写：Qwen2-VL / Qwen3-VL 自动识别、NF4 量化、跳过视觉塔、`describe()` 等只读工具、`info` 运行时元数据 |
| `scripts/vlm_service.py` | 增加 `--quantize` / `--max-pixels` / `--max-new-tokens`，`/health` 扩展元数据，新增 `GET /model`，参数校验 400、请求日志、启动日志 |
| `src/agent/vlm/http_client.py` | 本地调用显式禁用系统代理 |
| `run.py` | 启动日志显示权重与量化模式；探活同样禁用代理 |
| `src/server/app.py` | `/agent/vlm/status` 透出 `model_type` / `quantize` |
| `src/agent/vlm/__init__.py` | 导出 `describe` / `resolve_quantize` / `model_type_of` / `weight_bytes_of` |
| `tests/test_vlm_backend.py` | 新增 28 项契约测试（不加载模型、不占显存） |
| `cli.py` / `evaluator.py` / `prompts.py` / `router.py` | 面向用户的文案改为架构无关 |

### 13.3 接口清单

环境变量（`run.py` 自动继承给 VLM 子进程）：

| 变量 | 默认 | 说明 |
|---|---|---|
| `RE0_VLM_MODEL` | 现役 2B 目录 | 权重目录，需含 `config.json` |
| `RE0_VLM_QUANTIZE` | `auto` | 权重 > 6 GiB 自动 NF4；也可 `1` / `0` / `true` / `false` |
| `RE0_VLM_PORT` | `8010` | 服务端口 |
| `RE0_VLM_MAX_PIXELS` | 不限制 | 请求未指定 `max_pixels` 时的缺省上限 |

服务端 CLI：`--host` / `--port` / `--model` / `--quantize` / `--max-pixels` / `--max-new-tokens`。

| 端点 | 行为 |
|---|---|
| `GET /health` | 原有 `ok` / `model_path` / `device` / `device_name` 全部保留；新增 `model`（含 `model_type` / `model_class` / `quantize` / `vram_allocated_gb`）、`weights`、`config`、`uptime_s`、`requests` |
| `GET /model` | 只读运行时模型信息 |
| `POST /generate` | 契约完全不变；参数非法返回 400，模型异常返回 500（均带 `error_type`） |

### 13.4 启用步骤（现已完成，默认即生效）

```bat
:: 权重与依赖均已就位，直接启动即可（无需任何环境变量）
D:\RE.0\.venv\Scripts\python.exe run.py

:: 验证
curl http://127.0.0.1:8010/health
```

如需**临时退回 2B**：`set RE0_VLM_MODEL=D:\RE.0_vlm_spike\models\Qwen2-VL-2B-Instruct`
（此时 auto 会自动关闭 NF4）；如需临时限制分辨率：`set RE0_VLM_MAX_PIXELS=262144`。
单独起服务：`...\python.exe scripts\vlm_service.py --port 8010 --model <dir> --quantize 1`。

### 13.5 回退方式

- 退回现役 2B：去掉 `RE0_VLM_MODEL`（或指回 2B 目录）+ `RE0_VLM_QUANTIZE=0`。
- 模型加载失败时 `vlm_service.py` 以非零码退出，`run.py` 120 s 探活失败后自动回退规则版，
  主服务仍可用。

### 13.6 验证结果（本次实测）

| 项目 | 结果 |
|---|---|
| `tests/test_vlm_backend.py` | **28/28**，含模型识别、量化开关、HTTP 契约、代理环境端到端 |
| `tests/test_vlm_router.py` / `test_vlm_evaluator.py` | 10/10、9/9，全部通过 |
| 语法检查 | 7 个改动文件全部通过 |
| 真实 2B 冒烟（新服务） | `/health`、`/model`、`/generate` 文本与 JSON 均正常；`quantize=False`、显存 4.11 GB |
| `bitsandbytes 0.50.2` 自检 | **SUCCESS**，识别 CUDA 12.8 / sm_120，native 库可调用 |
| NF4 配置构造 | 成功，`llm_int8_skip_modules` 含视觉塔 |
| **NF4 端到端**（2B 强制量化） | 加载 14.7 s，显存 **1.42 GB**（bf16 为 4.11 GB），`generate` 与 `generate_json` 均正常 |

顺带修复的真实缺陷：本机存在全局代理且 `proxy_bypass('127.0.0.1') = False`，
原本 `HttpVLMClient` 与 `run.py` 的本地请求会被代理劫持；现两处均显式禁用代理，
并加了回归用例。

### 13.7 状态（已完成）

1. 4B 权重已下载（8.28 GB，ModelScope），`bitsandbytes 0.50.2` 已装并自检通过。
2. 4B 真实推理 A/B 已完成，见第十四节。
3. `512² vs 原图` 对照已完成，结论：4B 应放开分辨率（见 14.4）。
4. `Qwen3VLProcessor` 原生支持 `max_pixels`，客户端的 `TypeError` 回退作为兜底保留。
5. 仍待补：带真实缺陷样本的误报/检出评测、13 颗牙长时批量 p95。

---

## 十四、4B-NF4 实测验证报告（2026-11-04）

### 14.1 权重与环境

HF 直连与 hf-mirror 在本机均不可达（curl 000），**改用 ModelScope 官方仓库**
`Qwen/Qwen3-VL-4B-Instruct`，`modelscope 1.40.2` 下载，耗时 477 s（约 13 MB/s）。

```
目录：D:\RE.0_vlm_spike\models\Qwen3-VL-4B-Instruct
文件：15 个 / 8.28 GB
分片：4.626 GB + 3.640 GB（*.safetensors）
config：model_type=qwen3_vl, architectures=Qwen3VLForConditionalGeneration
        text 36 层 / hidden 2560，vision 24 层 / hidden 1024 / patch 16
processor：Qwen3VLProcessor（transformers 5.20.2），qwen-vl-utils 0.0.14
```

### 14.2 服务接口验证（端口 8012，`RE0_VLM_QUANTIZE=auto`）

| 项 | 结果 |
|---|---|
| 自动量化判定 | 权重 8.27 GB > 6 GiB → **NF4 自动开启** |
| `/health` | `model_type=qwen3_vl`、`model_class=Qwen3VLForConditionalGeneration`、`quantize=True`、显存 **2.71 GB** |
| `/model` | 正常 |
| `/generate` 文本 | ok，48 tok / 3.46 s |
| `/generate` JSON | ok，48 tok / 0.78 s，`payload={'action': 'answer'}` |
| GPU（服务存活时） | 3705 MiB used / 4106 MiB free，util 18% → **100% GPU，无 CPU offload** |
| 加载耗时 | 18.9 s |

> 排查记录：首次服务验证卡在"加载模型中"，原因是验证脚本用 `stdout=PIPE`
> 收集输出，被 transformers 的 tqdm 进度条写满管道缓冲导致子进程阻塞。
> **不是项目缺陷**——`run.py` 启动服务时不接管 stdout。改为日志文件重定向后正常。

### 14.3 A/B 汇总（8 条 Router + 5 颗牙 QC）

| 指标 | 2B-bf16（基线） | **4B-NF4** | 变化 |
|---|---:|---:|---|
| Router JSON 一次合法率 | 8/8 | **8/8** | 持平 |
| **Router 路由正确率** | **7/8 (87.5%)** | **8/8 (100%)** | **+12.5 pp** |
| Router p50 延迟 | 2.53 s | 4.15 s | +1.62 s |
| QC JSON 一次合法率 | 5/5 | **5/5** | 持平 |
| **QC validator 驳回条数（均值）** | **1.4** | **0.0** | **全部消除** |
| QC 平均耗时 | 10.04 s | 10.35 s | +3% |
| QC 缺陷误报 | 0 | 0 | 持平 |
| 峰值显存 | 4.39 GB | **4.16 GB** | **更省 0.23 GB** |
| 是否 offload | 无 | **无** | — |

**Router 唯一差异**：2B 把「帮我跑一个分割」错判成
`call_tool/run_segmentation`（没给路径却直接调用，正是 day8 记录的痛点之一），
4B 正确输出 `clarify` 请用户上传文件。

**QC 关键差异**：2B 在 5 颗牙里有 4 颗触发 validator 驳回
（2/0/2/2/1 条，多为输出与确定性指标矛盾被拦下），**4B 五颗全部 0 条驳回**，
说明它对 QC_SYSTEM 里那 10 余条硬规则的遵守度明显更高。

**速度**：QC 基本持平（+3%），Router 慢约 1.6 s——这是唯一需要权衡的代价，
换来的是路由正确率与规则遵守度的提升。

### 14.4 分辨率对照（4B-NF4，同一颗牙 FDI 11）

| max_pixels | 输入 token | 96 tok 耗时 | 峰值显存 |
|---|---:|---:|---:|
| 512² | 1193 | 9.65 s | 3.41 GB |
| **原图（不限制）** | **1851** | **10.39 s** | **4.16 GB** |

视觉信息 **+55%**，代价只有 **+0.74 s（+7.7%）和 +0.75 GB**，且 4.16 GB
远低于 7.96 GB。第十一节的判断得到验证：**4B 完全可以放开分辨率上限**。
建议把 `evaluator.py::analyze_sample()` 里硬编码的 `max_pixels=512*512`
放宽或去掉（该处是样本级分析唯一仍被限制的地方；单牙 QC 本来就不限）。

### 14.5 结论

1. 路径 A 端到端跑通，**换模型只需两个环境变量**，主服务零改动。
2. 4B-NF4 显存 2.71 GB 常驻，**比现役 2B-bf16 的 4.11 GB 还少**，
   全量在 GPU，不调用 CPU 做权重推理、不 offload。
3. 质量收益明确：路由正确率 87.5% → 100%，QC 规则驳回 1.4 → 0。
4. 代价主要是 Router 延迟 +1.6 s；QC 延迟几乎不变。
5. 建议采用 4B-NF4 作为默认 VLM，并同时放开样本级分析的 512² 限制。

### 14.6 局限与后续

- 样本量：Router 8 条、QC 5 颗牙，是冒烟级 A/B，不是全量 13 颗牙评测。
- 这 5 颗牙的 `defects` 全为 0（都是正常牙），因此**无法验证"误报下降 ≥30%"
  与缺陷检出能力**，需要带真实缺陷（额外边界环 / 非流形 / island）的样本再测。
- 4B 自由对话时自报"我是通义千问"，与 Router prompt 要求的
  "RE.0 齿科 3D 助手"身份可能冲突；Router 的 answer 文本建议加一条身份复核。
- 未测长时连续 13 颗牙批量（75 W 功耗墙下的 p95 与降频）。
- 复现：`docs/notes/vlm_4b_validation_results.json` 含逐条明细；
  当时用 `RE0_VLM_MODEL=<4B目录>` + `RE0_VLM_QUANTIZE=auto` 显式指定。

---

## 十五、4B 设为默认 + 放开样本级分辨率（已生效，2026-11-04）

### 15.1 改动清单

| 文件 | 改动 |
|---|---|
| `src/agent/vlm/qwen2vl.py` | `_DEFAULT_MODEL` 改为 4B 目录；新增 `_FALLBACK_MODEL`（2B）；候选顺序为「4B 两条 → 2B 两条」；错误提示与模块说明同步 |
| `run.py` | 启动日志显示默认 4B/NF4 与当前分辨率策略 |
| `src/agent/vlm/evaluator.py` | `QCEvaluator.__init__` 新增 `max_pixels`（默认 `None`，可读 `RE0_VLM_MAX_PIXELS`）；移除 `analyze_sample()` 两处硬编码 `512*512`（含 fallback 分支）；缓存 `inputs` 记录 `max_pixels` 并把旧格式缓存判为过期；CLI 新增 `--max-pixels`；新增 `import os` |
| `tests/test_vlm_backend.py` | 新增 10 项：默认 4B / 自动 NF4 / 显式 2B 不量化 / 4B 缺失回退 2B / 分辨率默认放开 / env 覆盖 / 旧缓存失效；合计 38 项 |

### 15.2 设计取舍

- **改默认路径解析，而不是在 `run.py` 里 `setdefault`**：这样服务、`app.py`、`cli.py`、
  `evaluator.py` 所有调用点统一生效，不会出现"主服务用 4B、CLI 仍用 2B"的割裂。
- **保留 2B 回退**：4B 权重目录不存在的机器会自动落到 2B，`auto` 阈值 6 GiB 又会
  自动关闭 NF4，因此**老环境不需要改任何配置**；显式 `RE0_VLM_MODEL` 始终优先。
- **分辨率策略下沉**：`QCEvaluator` 不再决定分辨率，由 VLM 客户端 / 服务的
  `RE0_VLM_MAX_PIXELS`（或 `--max-pixels`）统一控制，默认 `None` = 原图。
- **缓存键加入 `max_pixels`**：旧缓存（512² 时代）没有该字段，一律判过期重新生成，
  避免继续复用低分辨率结论。

### 15.3 端到端验证（**不设任何 VLM 环境变量**）

启动 `scripts/vlm_service.py --port 8013`，父进程显式移除
`RE0_VLM_MODEL` / `RE0_VLM_QUANTIZE` / `RE0_VLM_MAX_PIXELS`：

```
/health:
  model_path  : D:\RE.0_vlm_spike\models\Qwen3-VL-4B-Instruct
  model_type  : qwen3_vl / Qwen3VLForConditionalGeneration
  quantize    : True (mode=auto)      显存 2.71 GB    权重 8.27 GB
  max_pixels  : None (= 原图)

样本级分析（HttpVLMClient + QCEvaluator，真实病例，原图）:
  QCEvaluator.max_pixels = None
  耗时 10.6 s | status=warn score=0.7 findings=0 | notes=0
  summary: 缺失17号牙，其余牙位形态完整。
服务日志: generate json=1 max_new_tokens=512 max_pixels=none 耗时 10.53s
```

服务日志确认请求确实以 `max_pixels=none` 发出，不再是 512²。

### 15.4 回归结果

| 项目 | 结果 |
|---|---|
| `tests/test_vlm_backend.py` | **38/38** |
| `tests/test_vlm_router.py` | 10/10 |
| `tests/test_vlm_evaluator.py` | 9/9（含缓存复用用例） |
| 语法检查 | 8 个改动文件全部通过 |

### 15.5 当前默认行为与回退

**现在不设任何环境变量 = 4B-NF4 / 100% GPU / 原图输入 / 显存 2.71 GB。**

| 想做什么 | 设置 |
|---|---|
| 临时退回 2B | `RE0_VLM_MODEL=D:\RE.0_vlm_spike\models\Qwen2-VL-2B-Instruct` |
| 临时限制分辨率 | `RE0_VLM_MAX_PIXELS=262144` |
| 强制关闭量化 | `RE0_VLM_QUANTIZE=0` |
| 单次 CLI 限速 | `python -m src.agent.vlm.evaluator --sample-dir ... --max-pixels 262144` |
