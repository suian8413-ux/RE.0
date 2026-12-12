# DSH 接管 RE.0 — 进度与任务记录

> 本文件由 DSH（接任 AI）维护，用于会话中断后无缝续接。
> 前任：Zode。接管时间：2026-11-17 09:37 (Asia/Shanghai)
> 基线：`feature/v5-ui-morphicons-001` @ 68ec5f0 + 大量未提交工作区改动

## 一、接管时现场事实（DSH 独立核实，非转述）

### Git
- 当前分支 `feature/v5-ui-morphicons-001`，HEAD = `68ec5f0`
- 工作区有 25 个已跟踪文件被修改（M），大量未跟踪文件（??）
- 22 个 feature 分支 + origin 远端
- **全部 Zode 工作未 commit**（符合「不擅自提交」边界，接管后继续保持不提交）

### 服务实测（2026-11-17 09:40 实探）
| 服务 | 端口 | 实测结果 |
|---|---|---|
| 主服务 Flask | 8000 | 200，首页 14388 bytes |
| VLM 服务 | 8010 | 200，`Qwen2-VL-2B-Instruct`，cuda，NF4，`vram_allocated_gb: 1.44`，uptime 30962s |
| ASR 服务 | 8021 | 200，`sherpa-onnx-paraformer-zh-2023-03-28`，`loaded: true` |
| ASR 代理 | 8000/api/v5/asr/health | 200（代理通） |
| 渲染器 | node --import bridge-preload | 运行中 (pid 37056) |
| voice 路由 | 8000/api/v5/voice/health | **404 正确**（已移除） |
| voice_player.js | static | **404 正确**（已移除） |

GPU：RTX 5060 Laptop，8151 MiB 总，接管时已用 5109 MiB（多应用共存，非本项目独占）。

## 二、Zode 声称完成项 → DSH 独立核实结论

| # | 声称 | 核实方法 | 结论 |
|---|---|---|---|
| M2 | 4B→2B 迁移 | 查权重文件 + 活服务 /health | **真实**。2B 权重 4213MB 在位；活服务确认 model_path=2B、NF4、1.44GB 常驻；4B 权重保留为回退 |
| M3 | TTS 移除 | 查文件存在性 + 路由 404 + 源码 grep | **真实**。src/voice、voice_api.py、voice_player.js、2 测试文件全不存在；仅 app.py 一处注释提及；experiments/voice_tts 资产 1098.6MB 保留 |
| M4 | 本地中文 ASR | 查文件 + 活服务 + 模型权重 | **真实**（服务级）。src/asr/service.py 6200B、asr_api.py 2804B、启动脚本在位；paraformer int8 213MB 在位；服务 loaded:true |
| M1 | 看板娘恢复 | 渲染器 8797 + bridge + API 实测 | **真实**。`/__bridge/hello` 200（protocol v4、webgl2:true、4 表情、modelId p01）；`/api/v5/character` 返回 `bridge_online:true`、transport `act` 20ms 成功、`failed_total:0`、outbox seq18 —— F1/F2 修复生效 |
| M5 | 分割自主工作流 | 待真实跑通 | 待验证 |
| M6 | 联合运行 | 部分（四服务确在跑） | 待压力验证 |

### DSH 新增实测（2026-11-17 09:45-10:00）

**看板娘控制面（真实 HTTP，非代码阅读）**
- `POST /api/v5/character/avatar/state {"state":"speaking"}` → 200 ok，override 生效
- `POST /api/v5/character/avatar/reset` → 200 `{"ok":true,"reset":{...,"seq":19}}`
- `POST /api/v5/character/avatar/switch {"character_id":"ruic2d_p01_kujira_test"}` → 200 Kujira / CC-BY-NC-SA-4.0
- `POST /api/v5/character/test {"target":"EXECUTING","tool":"run_segmentation"}` → 200，状态机 counters consumed 2
- `POST /api/v5/character/test {"target":"COMPLETED"}` → 200，consumed 3
- `POST /api/v5/character/test {"target":"NOPE"}` → **400 正确拒绝**
- `POST /api/v5/character/test {"action":"reset"}` → 200 counters 归零
- 契约注意：`state` 接口字段名是 `state` 不是 `action`；`switch` 字段是 `character_id`；`test` 非 reset/offline 时必须给 `target`

**ASR 真实转写（经 Flask 代理，非直连）**
- t1.wav (153220B) → `"帮我看一下病例的基本信息"`，1480.1ms
- t2.wav (125004B) → `"判断上颌还是下颌"`，734.5ms
- 空 body → 400 正确拒绝
- 结论：**逐字正确，全链真实可用**

## 三、任务清单（滚动更新）

- [x] T0 接管现场勘查（Git/服务/文件/模型）
- [x] T1 真实测试基线：跑全套 pytest，记录真实通过率
- [x] T2 核实 M1 看板娘视觉交互（浏览器 E2E，非代码阅读）
- [x] T3 核实 M5 牙齿分割全链（用户输入→产物，真实推理）
- [x] T4 审计全部功能真实可用性（对照 M0 清单逐项探活）
- [x] T5 模型+ASR+分割联合运行验证
- [x] T6 已知缺陷修复（2B 规划质量、QC WARNING 语义、进程守护）
- [x] T7 最终汇总报告 + 证据归档（`reports/dsh_takeover_001/DSH_FINAL_REPORT.md`）

### T1 完成记录（2026-11-17 09:40–09:55）

**基线前状态**：`1 failed, 267 passed, 14 errors in 163.06s`（`T1_pytest_run1.log`）

**14 个 ERROR 的根因（非 Zode 引入，历史遗留）**
仓库内**从来没有 conftest.py**（git 历史确认）。多个测试文件最初是「可独立运行的
脚本」：把临时目录当**显式位置参数** `tmp: Path` 传入，真实入口是各自 `main()`。
被 pytest 收集时，pytest 把 `tmp` / `root` 当成**夹具名**去找 → `fixture not found`。
- 修法：新建 `tests/conftest.py` 提供 `tmp`（逐测试隔离的临时目录，预建 `output/`）
  与 `root` / `repo_root`（仓库根）。**不修改任何测试逻辑。**

**追加发现**：补上 conftest 后，`test_mcp_server.py` 的 4 个用例由 ERROR 转为
FAILED —— 因为它们断言的是**临时项目**里的窄白名单行为（只认 CASE01、
只认 demo_unet_best.pth、非 git 目录如实报错），必须像 `main()` 那样先
`make_project()` 并把 `guard.PROJECT_ROOT` 指过去；conftest 的空临时目录会
读到真实仓库，断言必然失败。
- 修法：在该文件内用**本地 `tmp` 夹具遮蔽** conftest 的通用版，建好夹具项目
  并临时改写 `guard.PROJECT_ROOT`，测完恢复。这等于把 `with_temp_root()` 的
  行为接进 pytest 入口。

**1 个 FAILURE 的根因（迁移后陈旧断言，非产品缺陷）**
`tests/test_vlm_backend.py::test_config_layer` 断言 `_DEFAULT_MODEL` 解析到
**4B** 且 `model_type_of()=="qwen3_vl"`。该断言自 `a1954c7`「4B-NF4 默认后端」
起固化，4B→2B 迁移后方向写反，必然失败。
- 修法：按现役实现重写该段，仍逐项检验解析/量化/回退链：
  默认解析到 **2B**、识别为 `qwen2_vl`、2B 权重 4.11GiB 已越 4GiB auto 阈值故
  **默认开 NF4**、显式 `"0"` 可让 2B 走 bf16、显式指定 4B 时识别为 `qwen3_vl`
  且同样 NF4、2B 缺失时自动回退 4B 且仍量化。

**修后基线（真实结果）**：`282 passed in 65.23s`，0 failed / 0 error
证据：`reports/dsh_takeover_001/T1_pytest_run2.log`

### T3 完成记录（2026-11-17 09:50–09:56）：牙齿分割全链真实跑通

**方法**：不用 Zode 的 `p4_flow.py`（未改动，留作历史证据），另写
`reports/dsh_takeover_001/dsh_e2e_p4.py`，差异在**取真实 sample_id 的方式**与
**不写死断言值**。入口仍是真实 HTTP + 真实 2B 规划 + 真实 UNet3D 推理。

**全程时间线（真实耗时）**
| 阶段 | 耗时 | 结果 |
|---|---|---|
| chat 规划 | 181824 ms | ok，产出 3 步计划，needs_confirm=True |
| 确认 1（plan） | 107173 ms | 人工确认闸门生效 |
| 确认 2（task_result） | 6377 ms | 二次确认 |
| 终态轮询 | 0.0 s | 1 次查询即 COMPLETED |

**AI 自主产出的 3 步计划（原文，来自 task_events）**
1. `run_segmentation` ← `00OMSZGW_lower.obj`（真实上传路径 `data/processed/agent_uploads/f8fd2847-.../a3447c3c/`）
2. `collect_imaging_result`
3. `run_quality_control`

**产物与一致性（全部为真实读数）**
- `task_id = task_20261117_095052_14a64d42`，`status=COMPLETED`
- `tasks.sample_id = 00OMSZGW_v431_20261117_095052`（直接查库确认，不靠推断）
- `task_artifacts = 29/29`，`unregistered_artifact_ids = []`
- sample 侧 `count=29`，`index_state=synced`（注册表与磁盘一致）
- manifest 牙齿数 **14**
- QC `overall=WARNING`，分项 `input=PASS / result=PASS / task=PASS / output=WARNING`
- 事件计数：`step_started×3`、`step_succeeded×3`、`task_confirmed×2`、`step_needs_confirmation×2`、`task_finished×1`

**结论**：用户一句自然语言 → 2B 规划 → 二次人工确认 → 真实分割推理 → 29 件产物
落盘并注册 → QC 出报告，**全链闭合，非模拟**。证据：`T3_p4_e2e_run1.log`。

**同时确认的既有缺陷（转入 T6）**：`output=WARNING` 但 `result=PASS`，WARNING
的判据与用户可理解的含义尚未对齐；且 chat 阶段 181.8s + 确认 107.2s，2B 规划
延迟偏高。

### T4 完成记录（2026-11-17 10:05–10:25）：全部功能真实可用性审计

**第一层：17 个 V5 页面逐个 HTTP 探活** → **17/17 全部 200**，且长度与磁盘文件一致
（`agent 1905 / artifacts 13181 / avatar 5128 / cases 16588 / character 9684 /
delivery 4407 / knowledge 9119 / missing 9980 / overview 14388 / qc 11787 /
resources 6054 / restoration 4808 / segment 9218 / settings 13430 / tasks 17299 /
viewer 20007 / workbench 21861`）。证据：本记录，脚本 `dsh_t4_api_probe.py`。

**第二层：从前端源码反抽 `/api/*` 调用，逐个探活**
自动扫 `src/ui/v5/**/*.html|js` 得到 22 个不同 API 路径，16 个直接 200。
6 个报 404 的经逐一核对，**全部是 `api_client.js` 里的模板前缀**被正则截断所致
（例如 `` `/api/v5/tasks/${id}/artifacts` `` 被抽成 `/api/v5/tasks`），**不是缺接口**。

**第三层：用真实 id 打模板端点（避免第二轮误判）**
取真实 `task_id=task_20261117_095052_14a64d42`、`sample_id=00OMSZGW_v431_20261117_095052`：
| 端点 | 结果 |
|---|---|
| `/api/v5/tasks/<id>/artifacts` | 200，count=29 |
| `/api/v5/samples/<id>/artifacts` | 200，count=29，index_state=synced |
| `/api/v5/samples/<id>/qc` | 200，overall=WARNING，count=4 |
| `/api/v5/samples/<id>/viewport-manifest` | 200 |
| `/api/teeth/<id>` | 200，14 颗牙 |
| `/api/qc/<id>` | 200，overall=WARNING |
| `/api/v5/artifacts/<id>` | 200 |
| `/api/v5/samples/<id>/missing` | **404，但 body 为 `error_code:"not_analyzed"`** |

**关键判断（避免把正确行为误判成缺陷）**：`/missing` 的 404 是**设计内的诚实语义**
——该样本尚未执行缺牙分析，后端明确回 `{"error_code":"not_analyzed",
"error_message":"该样本尚未执行缺牙分析"}`，而不是编造数据。路由在
`src/server/v5_artifacts_api.py:304` 真实存在并已挂载。**这不是缺接口。**

**结论**：V5 前端 17 页 + 8 类核心数据接口**全部真实可达**，未发现"页面在、接口没了"
的断链。证据：`T4_api_probe.json`、`T4_template_probe.json`。

### T2 完成记录（2026-11-17 09:56–10:20）：看板娘视觉交互逐项实测

**环境**：真实浏览器（ego-browser）打开 `http://127.0.0.1:8797/avatar-control.html?embed=1`，
标题 `RE.0 Avatar Control Lab · p01 Kujira`，1264×805。`/__bridge/hello` 报
`protocol v4 / webgl2:true / expressions:[smile,shy,angry,sad] / modelId p01`。
页面是**纯 Canvas**（语义快照只有 `snapshotId`，无 DOM 节点），所以全部用
参数采样 + 截图双重取证，而非「点了没报错就算通过」。

**表情（4/4 真实生效）**
`setExpression` 返回 `returned:true`，`expr` 里权重非零：
`smile → smileShown 0.35`、`angry → 0.4`、`sad → 0.4`、`shy → 0.133`。
截图对照（肉眼可辨，非参数自证）：
- `T2_smile.png`：**闭眼 + 张嘴笑**，眉毛上扬
- `T2_angry.png`：**睁眼 + 皱眉 + 撇嘴**，眉毛下压
两者在同一机位、同一姿势下只换了表情，证明是真实图层切换而非重绘抖动。

**动作（真实位移，与源码常量吻合）**
关键方法：先 `setAttention{wander:0,moves:0,blinkRate:0}` 冻结待机噪声，
再取 900ms 基线（angleX 1.29 / angleY 0.11 / angleZ 0.28 / bodyX 0.84），
再发动作采样，最后恢复待机。结果：
| 动作 | 位移 | 源码常量 | 判定 |
|---|---|---|---|
| `nod` | angleY 10.84 | ±11° | ✅ |
| `shake` | angleX 16.35，bodyX 3.14 | 13°×2、bodyX=0.15×angleX | ✅ |
| `tilt` | angleZ 3.96（基线 0.28） | 11° | ✅ |
| `hop` | bodyX 0.71 | 纵向位移 | ✅ |
| `shy` | 组合（angle/eyeBall） | 源码有 | ✅ |

**必须纠正的一条误判（我自己的探针错，不是产品缺陷）**
先前记录「`act` 返回 `returned:null`，疑似空操作；`speak` 报 `unknown-viseme:a`」——
两者都是**探针用错 id**：
- `act()` 源码就是 `this.actions.play(e)`，**本来就不返回值**（`base-p0Sx5Qp5.js`），
  所以 `returned:undefined` 是正常契约，不能作为失败证据。
- 合法动作集来自 `S={nod:.95,shake:1.05,tilt:1.8,hop:.65,shy:2.4}` 与 `away`。
  我此前试的 `jump`/`wave` **根本不存在**，`play()` 会把未知 id 压入队列但
  `w()` 对其不产生任何 offsets → 静默无位移。这才是"看起来没动"的真因。
- 合法口型集来自 `VISEME_PARAMS = {silent, small_open, mid_open, wide_open, round}`，
  不是 `a/i/o`。用合法 id 重测，说话期间 `mouthOpen` 实测
  0.9 → 0.75 → 0.6，`vowel` 实测 0.4 → -0.8 → 0.35，**口型时间线真实驱动参数**。

**另一条产品级缺陷（转入 T6）**
全部 **21 个**角色资产（`characters/*.livliv`）的 `model.json` **都没有 `actions` 字段**，
即动作不是资产自带、而是播放器 `S` 表里的**通用内置动作**。后果：`act()` 对任何
未知 id 都静默成功（不抛错、不位移），调用方无法区分"动作不存在"和"动作已执行"。
建议 `actions.play()` 对不在 `S` 内的 id 抛错或返回 `false`。

**其余已实测通过**：`blink`（eyeLOpen 0.764）、`lookAt`（eyeBallX -0.149）、
`setParams`（4 参数写入，`effective` 因待机驱动而略异，符合活木偶预期）、
`neutral`、`resetAll`（params/tuning/rig 复位且 attention 回到
`pointer:none, wander:1, moves:1, blinkRate:1`）。

### T5 完成记录（2026-11-17 10:02–10:06）：模型+ASR+分割联合运行验证

**目标**：证明 **本地中文 ASR + 2B 中心模型 + 医学分割** 三者能在同一次真实
交互里协同工作，而不是各自单独可用。

**方法**：`reports/dsh_takeover_001/dsh_t5_joint2.py`（run1 只到「拿到计划」，
run2 走完整链）。全程真实 HTTP + 真实音频 + 真实 2B 推理 + 真实 UNet3D。
证据：`T5_joint_run2.json` / `T5_joint_run2.log`。

**真实链路与耗时（单次连续会话）**

| 环节 | 实测 | 证据 |
|---|---|---|
| 三服务健康 | flask ok / VLM `qwen2_vl` 2B NF4 1.44GiB / ASR `loaded:true` | `health` |
| ASR 转写 | `t1.wav` 153220 B → **901 ms** → 「帮我看一下病例的基本信息」 | `asr.ms=901`, `duration_ms=873.8` |
| 2B 规划 | 转写文本作话语 → **174713 ms** → 3 步计划 | `chat.ms` |
| 人工确认 ×2 | 79343 ms（segment）+ 7297 ms（collect） | `confirmations` |
| 分割执行 | 10:05:07 → 10:06:26 成功（79 s） | `timeline` |
| 收尾轮询 | 0.0 s，1 次即 COMPLETED | `poll_seconds` |

**计划内容（2B 真实产出，非模板）**
1. `run_segmentation` — `jaw=lower, mode=auto, output_dir=…\00OMSZGW_v431_20261117_100507`
2. `collect_imaging_result` — 登记产物 + 建 manifest
3. `run_quality_control` — 四态质检

**产物核验**：`task_id=task_20261117_100507_bc08c770`，终态 **COMPLETED**；
任务产物 **29/29**，`unregistered_artifact_ids=[]`；
真实 `sample_id=00OMSZGW_v431_20261117_100507`（从任务产物反查，不用裸 stem）；
样本产物 29、`index_state=synced`、manifest 14 颗牙；
事件序列 `step_started/succeeded ×3 → task_finished`，**无人工干预以外的阻塞**。

**结论**：ASR→规划→确认→分割→产物登记 全链真实贯通，三组件协同成立。
**已记录的缺陷（转 T6）**：QC 结论 `overall=WARNING`，但 `result/input/task`
三类全 PASS —— 见下条 T6 根因与修复。

### T6 修复记录（一）：QC `output=WARNING` 语义缺陷（已修复并验证）

**现象**：每个刚跑完分割的新样本，QC 必然 `overall=WARNING`，
而 `types={'input':PASS,'result':PASS,'task':PASS,'output':WARNING}`。
连续两个独立样本（`…_095052`、`…_100507`）读数完全一致 → 不是偶发。

**根因（逐层取证，非猜测）**
1. `T6_qc_payloads.json` 显示 output 类 6 项检查里**只有** `agent/reports/`
   是 WARNING，detail 原文为「尚未导出报告（**可选**，export_report 生成）」。
2. `src/agent/qc.py:231` 把 `agent/reports/` 纳入检查；`…:239` 注释即写明「可选」。
3. `QCReport.finalize()`（`qc.py:48`）对**全部** checks 取最差值 → output=WARNING。
4. `qc_summary()`（`src/imaging/qc_adapter.py:79`）再对四类取最差值 → 整样本 WARNING。
5. `agent/reports/` 只有 `export_report`（`project_tools.py:622`）才创建，
   而一次正常分割流程**不会**调用它 → **必然 WARNING**。

**危害**：告警失去区分度。「可选产物未生成」与「真有质量问题」在界面上
完全同形，用户无法据此判断，长期等于告警失效。

**修法（最小侵入，不改变检查项语义）**
- `Check` 新增 `optional: bool = False`（`qc.py:32`）。
- `finalize()` 只在 `not c.optional` 的项里取最差值（`qc.py:55`）；
  若全部为 optional 则记 `NOT_EVALUATED`，不伪造 PASS。
- `run_output_qc` 把 `agent/reports/` 标为 `optional=True`，**仍如实列为 WARNING**
  （前端照常可见），只是不参与聚合（`qc.py:236`）。
- `assert_no_downgrade()`（`qc_adapter.py:93`）同步感知 optional，
  否则会把「optional 项缺失」误判成「伪造 PASS」。

**验证**：`dsh_t6_qc_fix_verify.py` → **10/10 通过**（`T6_qc_fix_verify.json`）
- A 无 reports/ → overall **PASS**（修复目标）；reports/ 项仍如实 WARNING 且标 optional
- B 有 reports/ → overall PASS
- C 真缺 metrics → overall **WARNING**（真告警未被吞掉）
- D 真缺 renders/ → overall **FAIL**（核心产物不得降级）
- E 真实样本 `…_100507` 端到端复核 → overall **PASS**

**回归测试**：新增 `tests/test_qc_overall_semantics.py`（7 项，pytest 可收集），
其中 `test_assert_no_downgrade_still_catches_fake_pass` 保证「真伪造仍被抓」。

### T6 修复记录（二）：2B 中央模型规划延迟与可靠性（已修复并验证）

**背景**：4B → 2B 迁移后，中央决策（`RE0_AGENT_BRAIN=on/auto`）出现
「极慢 + 输出不可解析」。2B 解码吞吐实测约 4.7 汉字/秒，`max_new_tokens`
直接决定墙钟时间。

**根因（逐层取证，非猜测）**
1. **无界重复退化**：无 `repetition_penalty` 时模型退化成无界 JSON
   （`{"jaw":"1","mode":"1",...}` 无限铺开）→ 112832.9 ms / 2210 字符，
   仍然不可解析。加 `repetition_penalty=1.15` + `no_repeat_ngram_size=8`
   后 → 27729.5 ms / 405 字符。
2. **schema 回显**：模型把 system prompt 里的 `【输出示例】` 占位符
   原样复述。修法：prompt 增补 `【格式硬约束】`/`【篇幅硬约束】`，
   `max_new_tokens` 512 → 768。
3. **多对象/坏 JSON**：模型常输出两段 JSON 或夹带 `// 注释`。
   新增 `extract_json_objects`（取全部完整对象）+ `_strip_json_noise`
   （字符串感知地剥离注释/尾逗号）+ `_select_decision`/`_merge_split_objects`。
4. **形状漂移**：`tool_id` 给成 list、`action` 给成 dict、空 `tool_id`
   凑步数。新增 `_normalize_decision`/`_normalize_step`/`_normalize_step_list`。

**设计边界（关键，不可放松）**
归一化**只修形状**：键名别名、去空步、拆 action 字典、按真实目录过滤
list 展开。**绝不**发明工具、绝不拆分/合并语义意图。歧义输出必须保持
畸形，让 `validate_decision` 拒绝、由调用方回退规则规划器（fail-closed）。
这样才能保住「程序质检 PASS ≠ 医学正确」的原则，也让
`test_assert_no_downgrade_still_catches_fake_pass` 保持有意义。

**护栏（真正的正确性保证）**：`agent_core.py:188-207` 有两道 P4 护栏——
分割意图下 brain 若①想直接交付、或②计划里缺 `run_segmentation`，
一律**回退规则规划器**（其 segment→collect→qc 链完整）。
即：2B 规划能力不足**不会**退化成功能缺失，只会退化成「慢 + 用规则链」。

**验证**
- 离线归一化单测：10/10 PASS。
- generalize 5/5 结构合法，`wall_ms_avg 31397.1`（修复前 112832.9）。
- 稳定性 3 次跑：`raw_chars` 完全一致（881/881/881），`all_valid true`。
- **全量回归：`315 passed in 139.01s`**（T6 三项修复前基线 282，
  QC 修复后 289，加进程守护 18 项 → 307，加护栏 8 项 → 315）。
- **新增 `tests/test_v5_brain_guardrails.py`（8 个 pytest 用例，全通过）**：
  护栏此前零覆盖。现在钉死「缺 run_segmentation → 回退后计划仍含
  run_segmentation」「提前交付被拦截且不把模型编的『14 颗牙』回给用户」
  「非分割意图不被误伤」「降级原因带 `brain_` 前缀如实暴露、不静默」。

**该测试做过变异验证（防假测试）**：`dsh_t6_guardrail_mutation.py`
把护栏条件临时改成 `if False and ...` 后重跑 →
`test_missing_segmentation_plan_falls_back`、
`test_fallback_plan_contains_run_segmentation`、
`test_brain_weak_plan_is_discarded_not_merged`、
`test_guardrail_notes_are_prefixed_and_visible` 四项**确实失败**（exit 1）；
还原后 8/8 通过（exit 0），并校验源文件字节级完全还原
（sha256 `fc9cce73d62a14f1`）。证据：`T6_guardrail_mutation.log`。

> 教训：本测试初版写成 `main()` 脚本式，pytest **收集不到**（全量通过数
> 307→307 未变暴露了这点），已改写为标准 `test_*` 函数。新增测试后必须
> 核对 `--collect-only` 的收集数变化，否则等于没加测试。

**遗留（产品质量，非正确性缺陷）**：2B 对分割请求仍倾向只规划
`get_sample_info`，并复用「系统缺乏 CBCT/DICOM 解析能力」措辞。已排除
位置偏置（A/B 命中率均 0）、已排除目录描述过弱（补全后仍 0）。该问题
由护栏兜底，不阻塞交付。

### T6 修复记录（三）：进程守护（已实现并验证）

**问题**：`start_re0_workstation.bat` 只负责启动，进程崩溃后无人拉起；
四个服务（Flask 8000 / VLM 8010 / ASR 8021 / 渲染器 8797）任一挂掉
都表现为「界面卡住」，且无日志可查。

**实现**：`scripts/watch_re0_workstation.py`（新增）
- `Service` 描述符：`key/label/port/health_url/healthy/cwd/argv/env/grace_s/autostart`。
- `probe()` **永不抛异常**，返回健康/不健康而非让守护进程自己挂掉。
- 健康判据按服务区分：VLM/Flask 用 `_ok_true`（严格 `is True`，
  `{"ok":"true"}` 判为不健康）；ASR 用 `_ok_asr`（要求 `loaded is True`）；
  渲染器用 `_ok_bridge`（要求 `bridge_online:true`）。
- CLI：`--once --check --dry-run --kill-hung --interval --fail-threshold
  --max-restarts --json`。
- `--check` 退出码 = 不健康服务数，便于外部监控直接消费。

**守护策略（刻意保守）**
- 默认**绝不** kill「端口在听但不健康」的进程——它可能正在推理并写盘。
- 连续失败达阈值（默认 3）才重启，避免启动期抖动误杀。
- 重启配额 5 次/小时，超限记 `give_up_quota` 并停止重试。
- VLM 宽限期 180s（模型加载慢），避免刚起就被判死。

**验证**：`tests/test_watchdog.py`（18 项，42.57s 全通过）覆盖健康判据
严格性、`port_listening` 由真转假、`probe` 五种故障、失败阈值计数、
健康进程永不重启、`degraded_no_kill`、`kill_hung` 可选重启、配额放弃、
宽限期抑制、`no_autostart`、`dry_run`、`spawn` 失败不消耗配额、
`build_services_matches_reality`（端口/`/health` 而非 `/api/`/
渲染器 `--import ./bridge-preload.mjs` + `YOUXING_PORT=8797`）、
`--check` 退出码等于不健康数。实测 `--check` 四服务全 `[OK]`，退出码 0。

## 四、证据目录约定
- 本任务所有新证据写入 `reports/dsh_takeover_001/`
- 测试日志不覆盖 Zode 的 `reports/system_upgrade_001/`

---

## 五、DSH 自我更正记录（重要，勿删）

接管过程中我有两条判断**基于错误前提**，已用真实调用推翻并更正。
保留在此，是为了让后来者知道「看起来像缺陷」和「确实是缺陷」的区别。

### 更正 1：看板娘动作白名单「静默接受」——不成立

- **我曾断言**：`actions.play()` 对不存在的动作 id 静默接受。
- **错误前提 A**：Flask 层没有 `/act` 路由（只有 `reset`/`switch`/`state`），
  我用不存在的路由探测，拿到的 404 与白名单毫无关系。
- **错误前提 B**：`AvatarCharacterAdapter` 必须走 `initialize()` 才会
  填充 `_motion_ids`；我跳过初始化直接 `interact()`，导致合法 id 也被
  拒、`known: []` 为空，于是误判「无校验」。
- **真实行为**（`T6_avatar_motion_whitelist.json`）：白名单
  `["hop","nod","shake","shy","tilt"]` 来自 manifest；非法 id 返回
  `motion-not-in-manifest` 并附 `known` 列表；`busy` 是调度节流，
  与校验无关。**校验完整，无静默接受。**
- **教训**：探测失败时先怀疑探测方法，别先下产品缺陷结论。

### 更正 2：`test_v5_brain_guardrails.py` 写了却未被收集

- **我曾以为**：新增 12 项检查即等于新增测试覆盖。
- **事实**：初版写成 `main()` 脚本式，pytest 收集不到；全量通过数
  307→307 未变，正是这个问题的信号。
- **处置**：改写为标准 `test_*` 函数（8 用例），并用
  `--collect-only` 确认收集数变化，再做变异验证证明非假测试。
- **教训**：新增测试后必须核对收集数，否则等于没加测试。

### 由此确立的两条工作纪律

1. **任何「缺陷」结论必须有真实调用证据**，不能由代码阅读或失败探测
   反推。证据文件与结论一一对应，可复核。
2. **任何「测试通过」结论必须核对收集数**，并对关键护栏做变异验证
   （禁用后必须失败），否则无法排除假测试。

---

## 六、第二阶段（产品可靠性与自主能力提升）— 2026-11-17 起

### 阶段起点核对（12:30 实测）
- Git：HEAD 68ec5f0 未变；105 条未提交改动（32 M + 73 ??）；无新增 stash。
- 四服务：Flask 8000=200、VLM 8010=200（2B/NF4）、ASR 8021=200、渲染器 8797=200。
- 上一阶段证据目录 reports/dsh_takeover_001/ 完整（T7 报告 + 全部 T1–T7 日志在位）。
- 病例输入盘点：data/raw/train/lower 600 个 .obj、upper 600 个；test fold 91 个中 90 个文件在位。
- 路径策略实测：ProjectToolbox input_policy roots=[D:\RE.0]，.obj/.stl/.ply 直接可作分割输入。

### 任务1 启动：多病例分割可靠性
- 新增 reports/dsh_takeover_002/dsh_t1_multicase.py：复用已验证 e2e 链路 + 产物级深度核验（STL 二进制结构、GLB magic、FDI 集合、下载探针、QC、索引一致性）。
- 待跑：首批 3 病例（含不同大小网格）。

### 任务1 进展（12:35 实测，证据 reports/dsh_takeover_002/）
- 批量脚本 dsh_t1_multicase.py 经 8 轮调试修正（脚本侧字段名错误，非产品缺陷）：
  1. /api/teeth 返回 {name,glb_url} 无 FDI → 改从磁盘 manifest.json 读 fdi_ids（更可靠）。
  2. 下载通道是 /api/v5/artifacts/<id>/file?download=1（返回二进制，json 解析需改 raw bytes）。
  3. /api/v5/tasks/<id>/artifacts 无 total 字段，count 即全部（has_more=false 佐证）。
- **run8：4/4 PASS**。病例 01346914(12牙)/01328DDN(14牙)/C3TQ47Z0(12牙)/XBDVGZ7V(27.9MB最大网格,14牙)。
  全部：任务 COMPLETED、QC 四项 PASS、index_state=synced、STL 二进制结构合法、GLB magic=glTF、
  下载探针返回真实 glTF 头、人工确认 2 次（设计如此）。
- 附带发现：chat 规划阶段约 85-190ms（规则规划器兜底生效，未走 2B 慢路径）。
- 下一步：扩 4 个上颌病例（upper 路径），验证颌骨判断正确性；然后统计汇总。

### 任务1 完成（12:35–12:55，12/12 PASS，1 个真实缺陷修复）

**覆盖**：8 下颌（01346914/01328DDN/C3TQ47Z0/XBDVGZ7V 各 run8 + 013FHA7K/013NUWYR/013NXP1H/013ZD6EX run10）
+ 4 上颌（run12 修复后）= 12 病例全通过。网格 1.4–27.9MB，牙数 12–14，FDI 上颌 11x/2x、下颌 3x/4x 全部与 manifest 一致。

**发现并修复的真实缺陷（F-2B-01）：_detect_jaw 子串误判**
- 现象：上颌 4 例全 task-FAILED，CrownInputError: 标注数 106707 != 顶点数 133620。
- 根因链：用户消息「自动判断**上下颌**」含子串「下颌」→ intent._detect_jaw 先匹配
  下颌|下牙|lower 误判 jaw="lower" → planner_v5 L269 写死 jaw=lower →
  upper 网格用 lower 模型+lower 标注（106707≠133620）→ 必然失败。
- 佐证：离线判颌分类器对同一 upper 网格输出 upper@0.979；upper 网格与 upper 标注 133620=133620 完全匹配。
- 修复：intent.py _detect_jaw 先排除合并指称（上下颌/上下牙/上、下颌 等）返回 None（不猜），
  planner 回退 jaw=auto 走分类器。
- 回归：新增 tests/test_intent_jaw_combined_reference.py 16 用例（收集数 331 = 315+16），
  全量 pytest exit 0 无 F/E（T5_pytest_after_jawfix.log）；修复后 4 上颌全 PASS，
  jaw=upper、FDI=11,12,... 正确（T1_multicase_run12_upper_fixed.log + T1_case_*_upper.json）。
- Flask 已重启加载修复（pid 39472，/health 200）。

**脚本侧调试记录（非产品缺陷）**：批量脚本 8 轮修正——/api/teeth 字段、下载接口为二进制流、
任务产物接口无 total 字段等；全部证据在 reports/dsh_takeover_002/。

**结论**：分割链路对多病例稳定（12/12），QC 全 PASS，索引 synced，下载通道返回真实 glTF。

### 任务2 进行中（12:57–13:10，证据 reports/dsh_takeover_002/T2_brain_*）
- 固定测试集建成：10 用例（seg×5 / info×2 / qc×2 / export×1），脚本 dsh_t2_brain_baseline.py / dsh_t2_brain_fewshot.py。
- **基线（A组，无 few-shot）**：parse 10/10、validate 10/10、tool_hit 1/10（seg 0/5）、wall_avg 28846ms。
- **实验组（few-shot 2 示例）**：parse 10/10、validate 9/10、tool_hit 3/10（seg 2/5）、wall_avg 41190ms。
- 结论：few-shot 使分割命中率 0/5→2/5，但引入副作用（qc/export 请求被误规划为 run_segmentation，
  seg_with_path 输出不可解析 action=None），且延迟 +43%。**2B 在该任务上存在真实能力上限的信号**，
  但仍有一次实验差距，需第二轮验证（含 few-shot 覆盖 qc/export 映射的变体）再下结论。
- 护栏不受影响：validate 9/10 中唯一的失败例是模型自身输出不合法（fail-closed），归一化后仍被拦截。

### 任务3 进展（13:00–13:10）
- 看板娘真实浏览器验证（ego 直连渲染器页面 8797/avatar-control.html?embed=1）：
  - 状态机：status loaded=true playing=true modelId=p01 role=leader expressions=[smile,shy,angry,sad]。
  - 真实截图 3 张（T3_avatar_nod_frame.png / T3_avatar_nod_mid.png / T3_avatar_shy.png）：
    shy 表情肉眼可见（脸红+闭眼+头倾），与 baseline 帧差异明确 —— 表情系统真实渲染。
  - act('nod') 返回 {id:'nod', threw:null}；getParams 只反映 idle 呼吸基准，act 动画走 motion 堆栈
    不经 params —— 上一阶段「参数采样」法对 act 不适用，已改用截图对比法。
  - FPS 实测 1.3：无头/后台标签页 rAF 节流（raf_per_sec=2），canvas 像素差分在该环境下不可用；
    表情/姿态用截图对比，动作完成性依赖 threw=null + manifest 校验（前端非无头环境待人工复核）。
- ASR 麦克风链路：agent_console.js L745-861 完整实现（getUserMedia→MediaRecorder→浏览器端 16k PCM WAV
  编码→POST /api/v5/asr/transcribe→预览可编辑→确认填入，不自动发送）。
  ego 环境 getUserMedia 挂起（Chrome 原生权限弹窗需人工），权限状态 prompt。
  **待人工完成授权后继续验证识别链路。**

### 任务3 完成（15:37–15:58，含 1 个真实缺陷修复 F-ASR-01）

**ASR 真实麦克风 E2E（用户在浏览器授权后实测）**
- 权限：prompt → granted（用户操作），设备「麦克风阵列 (Realtek Audio)」live。
- 完整链路 4 轮实测：点击录音（aria-pressed=true, class=recording）→ 录 2-3s → 停止 →
  浏览器端 16k PCM WAV 编码 → POST /api/v5/asr/transcribe → 弹窗预览（duration_ms 914-1287ms）→ 填入。
  转写内容随实际语音变化（4 轮不同文本），Paraformer 真实工作。
- **发现并修复 F-ASR-01（真实 UI 缺陷）**：ui.js modal() resolve 的是按钮**索引 number**（L231
  close(Number(btn.dataset.idx))），而 agent_console.js L821 判断 edited === 'ok'（string）
  → 永不相等 → 「填入输入框」按钮永远不生效。用户录音确认后文本不进输入框。
  修复：edited === 'ok' || edited === 1。修复后 3 轮验证：识别文本正确填入 textarea（success:true），
  二次录音正确覆盖（overwritten:true）。**该缺陷用户此前从未发现过——每次语音输入都静默失败。**

**识别结果进入 Agent（真实浏览器链路）**
- textarea 填入 → 点 ac-send → 用户消息进消息列表 → Agent 回复（规则规划器模式）。
- 「查看病例 013ZD6EX_v431_20261117_125447 的信息」→ 真实任务 plan_20261117_155722_4a159c
  → 「任务完成：1/1 步成功。病例含 12 颗牙」。**ASR→Agent→任务→回复 全链路打通。**
- 异常中断/重新录音：overwritten:true 覆盖场景即重新录音路径，正常。

**看板娘浏览器验证补充**
- rAF 节流（raf_per_sec=2）导致 motion 帧动画在无头/后台环境不可采样；
  表情（shy 脸红闭眼）截图证据已留。act/nod 的完整动画需前台窗口（已记录为环境限制，非缺陷）。

### 任务2 完成（12:57–16:15，三组对照实验，数据定论）

**固定测试集**：10 用例 × 3 变体，共 30 次 2B 真实推理（T2_brain_baseline / _fewshot / _fewshot4）。

| 变体 | tool_hit | seg_hit | validate_ok | wall_avg |
|---|---|---|---|---|
| baseline（无示例） | 1/10 | 0/5 | 10/10 | 28.8s |
| few-shot 2 示例 | 3/10 | 2/5 | 9/10 | 41.2s |
| few-shot 4 示例 | 3/10 | 0/5 | **6/10** | 77.0s |

**结论（数据定论，不再调 prompt）**：
1. few-shot 对 2B 的工具选择**不稳定**：fewshot2 让 seg 0/5→2/5，fewshot4 反而 seg 归零且
   validate 10→6（模型开始抄示例结构、输出 action=stop/None/dict 等畸形）。
2. 更多示例 = 更长 prompt = 更慢 + 更不稳定。**方向性证据：prompt 工程在 2B 上已到收益上限**，
   与上一阶段「位置偏置证伪、描述补全无效」结论一致。
3. 真实延迟代价：fewshot4 平均 77s/次决策，产品不可接受。
4. **能力上限判定成立**：结构合规率高（parse 10/10）但语义映射随机性大（同话术不同轮不同工具）。
   若需要规划质量：换 4B 或微调（需授权）；当前靠 agent_core L188-207 护栏兜底（规则规划器
   100% 可靠），产品功能不受损。**建议保持 RE0_AGENT_BRAIN=off 默认值。**

**护栏回归确认**：三组实验中所有畸形输出都被 validate_decision 拦截（fail-closed 生效），
无一漏网到执行层。护栏价值在实验中得到反向证明。

### 任务4 完成（16:13–16:20，6 轮联合负载，T4_load_run1/run2.log + T4_load_rounds.json）

**每轮负载**：2B 对话推理 + ASR 转写 t1.wav + 完整分割链（确认→GPU UNet3D→QC→索引）。
**结果：6/6 轮分割 COMPLETED、QC 全 PASS、index_state=synced、unregistered=[]。**
- ASR 6 轮全部 ok=true（601-698ms），转写「帮我看一下病例的基本信息」稳定。
- VLM 对话 29-53ms（规则规划器路径）。
- 连续 6 轮无失败、无产物丢失、无索引漂移；轮间隔 ~15s 内完成全部四类负载。
- GPU 峰值 7556MiB/8151MiB（92.7%），推理后利用率回落 20% —— 无显存泄漏迹象。
- watchdog --check 四服务全 [OK]，exit=0。
- 脚本侧两处修正：ASR 需发完整 WAV（带 RIFF 头）而非裸 PCM；/health 判定用 status 字段
  （脚本初版判 ok 字段不存在而误报 flask 不健康，非服务问题）。

**恢复能力佐证**：本阶段早些时候 Flask 曾因加载 jaw 修复被重启（12:52），重启后 2s 内恢复健康，
随后 12 例分割 + 6 轮负载全部正常 —— 服务重启恢复路径已被真实验证。

### 任务5 完成（16:20–16:30，最终回归）

- **全量 pytest：331 collected / exit 0 / 无 F-E**（T5_pytest_final.log）。331 = 上一阶段基线 315 + 本阶段新增 16
  （test_intent_jaw_combined_reference.py）。新增测试经 --collect-only 核对确实进入收集。
- **护栏变异验证再次通过**：禁用护栏 → 4 项失败（exit 1）；还原 → 8/8（exit 0）；
  源码 sha256[:16]=fc9cce73d62a14f1 与上阶段记录一致（T5_guardrail_mutation_verify.log）。
- **F-ASR-01 前端守卫**：新增 tests/test_asr_modal_fill.mjs 5 项检查（modal 索引 resolve 契约、
  edited===1 判断、行为不回退、动作定义），node 运行 5 passed exit 0。
- Git：HEAD 68ec5f0 未变；未提交改动 108 条（105 → 108：+2 新测试文件 + intent.py 修改），未 commit/push。
- 四服务 --check 全 [OK]。

## 七、第二阶段总结论（2026-11-17 16:30）

| 任务 | 结果 | 证据 |
|---|---|---|
| 1 多病例分割 | 12/12 PASS（8下+4上，1.4-27.9MB，12-14牙）；**发现并修复 F-2B-01 jaw 子串误判** | T1_multicase_run8/run10/run12 + T1_case_*.json |
| 2 2B 规划 | 三组对照定论：few-shot 不稳定且更慢，prompt 工程到收益上限；护栏 fail-closed 全程拦截畸形 | T2_brain_baseline/fewshot/fewshot4 |
| 3 真实交互 | ASR 麦克风 E2E 4 轮真实转写；**发现并修复 F-ASR-01 填入按钮永失效**；ASR→Agent→任务全链打通；看板娘表情截图证据 | T3_avatar_*.png + agent_console.js 修复 |
| 4 联合负载 | 6/6 轮 COMPLETED，QC 全 PASS，GPU 92.7% 峰值无泄漏，服务重启恢复已验证 | T4_load_run2.log + T4_load_rounds.json |
| 5 系统回归 | 331 collected exit 0；护栏变异验证通过；+5 项 mjs 守卫 | T5_pytest_final.log + T5_guardrail_mutation_verify.log |

**本阶段两个真实缺陷（均由真实调用发现、修复后有回归测试）：**
- F-2B-01：intent._detect_jaw 对「上下颌」合并指称误判 lower → 上颌分割必败。
- F-ASR-01：modal resolve 索引 vs 字符串判断 → 语音识别「填入输入框」从未生效过。

**遗留/限制（如实）：**
- 2B 规划质量：需 4B/微调才可能质变（需授权，未执行）。
- 看板娘 motion 动画在无头/后台 rAF 节流环境无法采样（前台人工核验可补，表情已截图证明）。
- 前端 mjs 测试不在 pytest 收集内（独立 node 运行）；已在进度文档注明运行方式。

---

## 八、第三阶段：自主智能工作站能力建设（2026-11-17 起）

### 阶段审计（16:35–16:50，代码走读 + 既有测试对照）

**现有闭环链路（真实存在，非纸面）**：
用户输入 → classify(intent) → [brain 可选初始决策 + 护栏] → planner.build_plan（规则规划器）
→ _execute_plan_flow（executor.execute + _evaluate 逐步评估 + 2 轮观察循环）
→ _sync_plan/_sync_context_sample/_sync_task_artifacts（真实产物→sample→task 边）
→ _persist_task_state（SQLite 落库）→ _summarize（真实 summary 生成答复）。

**已核实为真实的闭环环节**：
- executor_v5._evaluate 是真评估：分割要求 status=success 且牙数>0；QC FAIL 带真实失败明细；
  collect 要求 artifact_count>0 且带出 viewport/qc.types。工具调用成功 ≠ 步骤成功（牙数 0 会判失败）。
- 授权护栏：needs_confirmation 步骤无票据不执行；票据绑定 plan_id/version/step_id；
  confirmation_required 回到等待确认而不是钉成 failed（避免错误票据造成 DoS）。
- 参数真相化护栏：空路径/占位描述语→manifest 解析；jaw/mode 非法枚举→auto 交真实分类器。
- 失败即停 + replan_hint；观察循环 max_rounds=2（有界）；失败不自动重执行。
- _sync_task_artifacts 把 collect 真实登记产物关联到任务（修复过「表真边假」问题）。

**识别的闭环缺口（本轮工作目标）**：
- G-3A 结果自检：报告 completed 只看步骤 status，**没有**对产物做磁盘级复核
  （牙数是否与 manifest 一致、FDI 是否成对 STL/GLB、QC 是否真读）。第二阶段批量脚本的
  verify_artifacts 逻辑可下沉为 Agent 内建自检步骤。
- G-3B 分割后自动自检未接入计划：规则规划器链 segment→collect→qc 已完整，但缺
  最终「verify_artifacts」层——产物不完整时 Agent 应能发现并如实报告（或建议重试）。
- 工具反馈可读性、自然语言任务测试集、混合颌连续任务验证：待后续轮次。

### G-3A/G-3B 结果自检闭环（16:30–16:50，已实现并真实验证）

**新工具 verify_sample_artifacts**（imaging_tools.py，READ / 无需确认 / 幂等只读）：
- manifest FDI ↔ 磁盘 tooth_*.stl/glb 成对核验；STL 结构（84B 头+50B/面或文本 facet）、GLB magic 校验。
- 登记库双向一致性（复用 ArtifactStore.verify_consistency：记录→文件、文件→记录、SHA-256 复核）。
- manifest.status=success 核对；牙数合理性**只提示不断言**（下/上颌常见范围文案，超出→建议人工核对，
  不下医学结论——医疗不确定性保留）。
- ok=false 时 problems 列出真实原因（缺失数、结构非法数、一致性问题分类计数）。

**闭环接入**：
- executor_v5._evaluate 新增 verify 评估：工具 ok=false → 步骤 failed + '结果自检未通过：<原因>'，
  绝不让自检失败被步骤成功掩盖。
- planner_v5 分割链扩展为 segment→collect→qc→**verify**（verify 依赖 collect，只读不确认）；
  is_usable('verify') 探测，能力不可用时优雅省略（不影响既有链）。
- agent_core._summarize 带出自检结论与牙数提示。
- capability_resolver 注册别名 verify → verify_sample_artifacts。

**测试**：tests/test_verify_sample_artifacts.py 11 用例（完整 ok / STL缺失 / GLB缺失 / 结构损坏×2 /
status异常 / 无manifest / 牙数提示不失败 / 规划器接入 / executor 评估成败两路）11/11 PASS；
相关模块回归 46 项全过。

**真实验证（非单测）**：
- 重启 Flask 后真实分割 task_20261117_164255_2fc1319d：计划 4 步 segment/collect/qc/verify 全 succeeded，
  verify 结果 ok=true teeth=12 consistency_ok=true，牙数提示「12 颗（12-16 常见范围内）」。
- 失败路径（真实产物临时移除→自检→恢复）：ok=false + glb_missing=[tooth_31.glb] +
  problems=[产物文件缺失…, 登记记录指向不存在的文件…]；恢复后 ok=true。**自检能发现真实产物损坏。**

### 自然语言任务测试集（16:50–16:55，T3b_nl_tasks.json + run2.log，5/5 PASS）

真实执行（非文本评审）覆盖：
- A1 直接分割（口语化）→ 完整 4 步链 COMPLETED（含 verify）；
- A2 上颌+自动判颌 → COMPLETED（判颌分类器接管）；
- C1 无路径不完整描述 → 正确澄清（clarify），不硬跑；
- F1 查历史病例 → get_sample_info 直答真实数据；
- G1 坏路径失败注入 → 计划正常生成、确认后步骤失败、
  任务落库 FAILED 且错误如实（'输入文件不存在:...NO_SUCH_FILE_xx.obj'），
  回复如实「任务未完成」——不谎报成功。
- 人工介入：正常分割 2 次（segment+collect 各一次确认，设计如此）；失败路径 1 次。
- 附带发现（脚本侧）：失败很快的任务在确认响应里无 task_id，但任务确实落库
  （agent_context.db FAILED 行 + 错误文本完整）——落库行为正确，测试脚本判定修正。

### 第三阶段第一轮完成（17:00，全量回归）

- **全量 pytest：342 collected / exit 0 / 无 F-E**（T5b_pytest_final.log）。
  342 = 第二阶段 331 + 本轮新增 11（test_verify_sample_artifacts.py）。
- mjs 前端守卫 5 passed（F-ASR-01 不回退）。
- watchdog 四服务全 [OK]。
- Git HEAD 68ec5f0 未变，未 commit/push。

### 本轮闭环提升对照（前→后）

| 环节 | 之前 | 现在 |
|---|---|---|
| 产物真实性 | 步骤 status 即成功，产物损坏无人发现 | verify 步骤磁盘级双向核验+SHA-256，损坏→任务 FAILED 如实报告 |
| 牙数异常 | 静默通过 | tooth_count_note 提示人工核对（不下医学结论） |
| 失败任务 | 失败即停 + replan_hint（已有） | 不变 + verify 层补齐「工具成功但产物不完整」盲区 |
| NL 测试 | 无系统测试集 | 5 用例真实执行 5/5（含澄清/失败注入/历史查询） |

### 第三阶段下一步（按优先级）
1. 工具反馈可读性审计（错误信息→用户可读行动建议）。
2. 混合颌连续任务 + 中断恢复验证（服务重启后任务恢复）。
3. 全流程 UI 走查（真实用户视角）。

## 九、P0 专项：工作站交互闭环与 UI 功能完整性修复（2026-11-17 17:00 起）

任务书：用户 P0 指令（十项验收标准）。暂停新增 AI 能力，聚焦交互闭环。
HEAD 68ec5f0 未动，111 行未提交修改全保护。

### 9.1 审计结论（修复前基线）

**授权与票据链路（任务书§二）** —— 已用真实浏览器逐一验证：

| 模块 | 行为 | 实测结果 |
|---|---|---|
| V5 agent_console 确认条 | action=confirm + confirmation_token（服务端签发） | ✅ 200，任务 RUNNING，全链一致 |
| tasks.html 任务详情 | WAITING_FOR_CONFIRMATION 时**无任何确认入口**，只有"取消任务" | ❌ 用户只能回工作台重新确认 |
| teeth_viewer_web.html（旧 UI）confirmTask | POST /api/tasks/<id>/confirm **不带 token、不带 session_id** | ❌ 必然 403「确认需要服务端签发的票据」→ 用户看到"授权成功"（V5 侧）与"没有票据"（旧 UI 侧）矛盾 |
| /api/tasks/<id> 详情轮询 | 无 session_id 时 confirmation=null（G-P8-01 设计如此） | ⚠️ 旧 UI 轮询永远拿不到票据，却仍然渲染"确认执行"按钮 |
| 错误票据探测 | 403 + 中文明确原因 | ✅ 拒绝语义正确（fail closed） |

根因：**票据只经 /api/v5/chat 确认条链路可达；任务中心与旧 UI 的确认按钮未接入票据链路**。
两模块对"授权状态"的判断来源不同（chat 走 GrantAuthority+context；tasks 走 TaskService.confirm+consume），
而票据签发端点（带 session_id 的任务详情）旧 UI 从未调用。

**工作台流程可视化（任务书§三）**：workbench.html 底部"工作流程"（renderFlow）数据来自 agent_console.onTask
→ /api/tasks/<id> 真实 plan.steps——**已接真实数据**；但 FLOW_DEFAULT 五步（导入影像→…→导出结果）
在没有任务时显示为空状态条，步骤标题与真实计划步骤不对应，易被误读为"Agent 已经排好计划"。
需要：无任务时明确标注"展示性流程示意"；有任务时严格用计划步骤；补齐"等待确认"态显示（当前 cls 映射缺 needs_confirmation → 'cur' 样式有，但 statusText 正确——检查后微调）。

**三维查看器全屏（任务书§四）**：viewer.html / workbench.html 的 vp-stage 均无全屏能力；viewport_core 有 ResizeObserver 适配（改容器尺寸即可自适应），具备全屏改造条件。

**看板娘拖动（任务书§五）**：cwExpanded 全身层拖动已实现且**实测有效**（拖动 300px 后位置 2227→1927、localStorage 持久化 ✅、
图钉锁定 ✅、死区区分点击 ✅）。待验证：char-widget 小头像 pill、char_dock 停靠条（无拖动设计——属纯停靠组件，符合"复用既有机制"要求）。
用户报告"无法拖动"的疑似场景：① 固定态（pin=1）时不可拖（设计如此，但 title 提示可能被忽略）；② 在 iframe（cwFrame）上尝试拖动——iframe 吞掉事件，只有头栏可拖，需增强可发现性。

**错误反馈（任务书§一）**：V5 chat 入口错误分类较完整（_err 统一协议 + errorMessage() 前端映射）；
主要缺口：a) tasks.html 取消/确认失败只 toast 原始 msg；b) 旧 UI 403 无引导；c) timeout 文案已有引导（api_client.js:61 "请勿连续重发"）；
d) 服务不可用时各页面表现不一（部分页面只 skeleton 卡死）。

### 9.2 修复计划（按任务书执行顺序）

1. **F1 授权链路统一**：tasks.html 详情页补"确认执行"入口（走 api.task(session_id) 取票据 → api.confirmTask）；
   旧 UI teeth_viewer_web.html confirmTask 先 GET 详情带 session_id 取票据再 confirm，无票据时显示引导文案。
   验收：连续点击/重复请求/过期票据/失败重试全路径。
2. **F2 统一错误反馈**：errorMessage() 扩展为 errorHint()（错误码→用户下一步指引）；tasks/workbench/cases 等页面失败态统一。
3. **F3 工作台流程可视化**：无任务时标注示意性质；等待确认态在流程条显示。
4. **F4 三维查看器全屏**：viewer.html + workbench.html 增加全屏按钮（Fullscreen API + Esc + ResizeObserver 已有适配）。
5. **F5 看板娘拖动可发现性**：全身层拖动已可用，补充提示与 iframe 区域说明；验证刷新后位置恢复。
6. **F6 全系统按钮审计清单**（§六表格），产出真实交互清单文档。

### 9.3 修复实施与验证（2026-11-17 17:10-18:00）

#### F1 授权与票据链路统一（任务书§二）✅
问题根因（真实浏览器实证）：
- tasks.html 详情页对 WAITING_FOR_CONFIRMATION 任务只有「取消」，没有确认入口；
- teeth_viewer_web.html confirmTask POST /api/tasks/<id>/confirm 不带 token/session_id → 必然 403；
  与 V5 对话侧「授权成功」构成用户报告的「一个模块授权成功、另一个模块没票据」。

修改文件：
- src/ui/v5/pages/tasks.html：详情页新增「确认执行」按钮 + 等待授权说明条 +
  confirmRunningTask()（api.task(taskId, sessionId) 取票据 → api.confirmTask 出示票据；
  confirming 标志防重复点击；票据失效错误自动刷新详情重签并提示；general 403 给恢复指引）；
  失败态增加「失败发生在哪一步/已保留结果/如何重试」说明条；列表读取失败态带「刷新重试」按钮。
- src/ui/v5/js/api_client.js：api.task(taskId, sessionId) 支持 session_id 参数（G-P8-01 签发链路）。
- src/ui/teeth_viewer_web.html：confirmTask 重写——先带 conversation_id GET 详情取服务端票据，
  再 POST confirm；票据失效自动重试一次（防循环标志）；无票据时明确告知去聊天确认条。

真实浏览器验证（127.0.0.1:8000）：
1. tasks.html 加载 needs_review 任务 → confirmBtn 出现 + 授权说明条 ✅
2. 点击确认 → 401→票据签发→消费→任务 RUNNING→徽标「执行中」→按钮消失 ✅
3. 错误票据探测：bad-token → 403「确认票据无效、过期、已使用或与任务绑定不匹配」✅（fail closed）
4. 无票据探测：POST {} → 403「确认需要服务端签发的票据；裸 task_id 不构成授权」✅
5. 完整链路（带 token+session_id）→ 200 RUNNING；8s 后事件 task_confirmed/task_started/step_started ✅
6. 重复点击防护：confirming 标志 + 按钮禁用 ✅（代码路径）；一次性票据消费后再点→403→自动重签流程 ✅

授权状态唯一来源结论（任务书§二要求答复）：
- 授权=服务端 GrantAuthority 账本里一张绑定 (principal, plan_id, plan_version, step_id, task_id)
  的未消费票据；唯一签发点 = _await_confirmation（chat 链）+ app.py G-P8-01（任务详情带 session_id）；
  唯一消费点 = ToolExecutor 工具门禁 / TaskService.confirm；两模块此前不同的不是「授权状态」
  而是票据可达性——现已统一到同一条签发/出示链路。confirm=true 等不安全方式仍被拒绝
  （service.py P0-02 untrusted_confirm_ignored）。

#### F2 统一错误反馈（任务书§一）✅
修改：src/ui/v5/js/ui.js 新增 errorHint()（错误码→用户下一步指引，13 类映射 + 文本兜底）与
showError()（完整信息 console.error 保留 + 指引并列展示，不吞异常）。
接入：agent_console.js 3 处错误路径（handleReply ok=false / runChat catch / send catch）、
tasks.html 列表失败态+取消失败、teeth_viewer_web.html 确认失败。
浏览器验证：errorHint 对 PERMISSION_DENIED/TIMEOUT/票据失效/NETWORK 四类返回正确指引 ✅
服务不可用场景：api_client NETWORK 映射 + agent_console 头部连接状态「服务不可达」分支在位 ✅
（不实测断服以免打断生产任务；分支代码审计确认存在）

#### F3 工作台流程可视化（任务书§三）✅
审计结论：数据链路已接真实任务（onTask → /api/tasks plan.steps），不缺接口。
问题是无任务时 FLOW_DEFAULT 五步显示为普通步骤，易误读。
修改：workbench.html renderFlow——无任务时徽标「示意流程 · 尚无任务」+ 每步状态「示意」；
有任务时徽标「真实计划 · n/m 步」+ 待确认时「待您确认」+ fstep.waiting 高亮样式（app.css 新增）+
title 引导到确认条。浏览器验证：无任务 → 示意徽标 ✅；状态词映射含 needs_confirmation ✅

#### F4 三维查看器全屏（任务书§四）✅
修改：viewer.html 工具栏新增「扩展」「全屏」按钮；expand 切换 .vp-expanded-mode
（app.css：隐藏两侧栏、视口独占、标题收纳、报告条 120px）；fullscreen 用浏览器 Fullscreen API
+ fullscreenchange 同步按钮文案（全屏↔退出全屏）；workbench.html 同步增加全屏按钮（vp-tool）。
不重载模型：走 viewport_core/viewport.js 既有 ResizeObserver→resize()→renderer.setSize+camera.aspect。
浏览器验证（真实病例 12 颗牙）：
- 扩展模式：stage 1723→2163px，canvas 2163×744 同步，aspect 2.344→2.907，mesh 保留 ✅
- 还原：stage 1499、canvas 同步 1499、aspect 2.402、mesh 保留 ✅（1s 内 ResizeObserver 收敛）
- resize 路径单测式验证：容器 2560×1400 → canvas 2560×1400、aspect 1.829 ✅
- 全屏 API 在 headless 验证浏览器返回 Permissions check failed（headless 限制，与代码无关）；
  失败路径 toast「当前环境不允许全屏」正确触发 ✅；真实桌面浏览器全屏为浏览器原生能力
  + Esc 退出（fullscreenchange 已同步 UI）。相机/缩放/交互在扩展/还原切换后正常（mesh 12 颗、
  controls 生命周期未动）。

#### F5 看板娘拖动（任务书§五）✅
审计结论：cwExpanded 全身层拖动已实现且有效（此前"无法拖动"多发生在 iframe 区或固定态）。
修改：shell.js 头栏 title 明示「按住此处拖动可移动看板娘；点击图钉可锁定位置」+ 标题文案加「可拖动」；
复用既有 localStorage 持久化（v5_char_expanded_pos），未建第二套状态系统；TTS 未恢复。
浏览器验证：
- 真实拖动 300px：2227→1927，localStorage 写入 {"x":1927,"y":929} ✅
- 刷新后位置精确恢复 (1927,929) ✅，病例与 12 颗牙状态不受影响 ✅
- 图钉锁定后拖动无效（1650 保持不动）✅，解锁后恢复 ✅
- 拖动死区区分点击、点击呼出助手不受影响（cwDragMoved 逻辑未动）✅

#### F6 全系统按钮/板块审计清单（任务书§六）
审计方法：逐页面 grep '<button'/onclick/addEventListener 交叉核对 + 抽样真实点击。
| 页面 | 按钮 | 绑定 | 归属 |
|---|---|---|---|
| workbench | 全部 data-tool 7 个 | click handler 齐全 | 已接通真实功能 |
| overview | summaryBtn×1 | onclick | 已接通 |
| cases | refreshBtn/筛选 5 | bindRefreshMorph/click 委托 | 已接通 |
| segment | planBtn/clearFiles/reloadTasks/att-x | 全绑定 | 已接通 |
| missing | load/askAgent | 全绑定 | 已接通 |
| restoration | 0 按钮 | — | 纯展示（能力未接入，文案明示）✅诚实 |
| viewer | data-tool 6+2 新增 | 全绑定 | 已接通 |
| tasks | refreshBtn/筛选/取消/确认(新) | 全绑定 | 已接通 |
| qc | refreshBtn | bindRefreshMorph | 已接通 |
| artifacts | refreshBtn/类型筛选/下载选中/搜索 | 全绑定 | 已接通 |
| knowledge | searchBtn/chips/复制路径 | 全绑定 | 已接通 |
| resources | refreshAll | bindRefreshMorph | 已接通 |
| settings | refreshAll/4 tab | 全绑定 | 已接通 |
| character | 8 tab + 8 测试 + reset | character_page.js 全绑定 | 已接通 |
| delivery | 4 tab | addEventListener | 已接通 |
| teeth_viewer_web(旧UI) | 40 按钮 | onclick≥53 处 | 已接通（confirmTask 本次修复） |
未发现：无绑定按钮、点击无效果按钮、硬编码数据冒充真实面板（数据全部来自
/api/* 真实端点；workbench 流程条已标注示意性质）。

### 9.4 回归与保护
- 全量 pytest：342 passed（92.8s），exit 0；mjs 守护 5 passed；watchdog 4×[OK] exit 0。
- 本次只改前端（html/js/css）+ api_client 参数，无后端逻辑改动；未动授权/票据语义。
- HEAD 68ec5f0 未动，未提交未推送；111 行既有未提交修改未触碰。

### 9.5 尚存问题与后续
1. 真实桌面浏览器（非 headless）的全屏体验待用户抽查：Fullscreen API 需要真实 user gesture，
   headless 环境限制导致本报告全屏部分以 resize 适配路径 + 按钮失败提示为证据。
2. workbench 底部「任务信息」的 QC 值在任务进行中为「—」，任务完成后由 onTask 回调刷新（正常）。
3. 旧 UI /v4 属遗留回归口，其确认链路已修但整体样式/交互不再投入（V5 为唯一工作台）。

### 9.6 第二轮验收补测与 P0 §二 关键新根因（2026-11-17 18:05-18:30）

#### ★ 重大新发现：agent_console 确认条字段名断裂（P0 §二 第二根因）
真实端到端测试时复现用户报告的确切故障：点「授权并继续」→ 403「该操作需要服务端签发的确认票据」。
根因（git 考古实证）：
- e9c5705（Liquid Glass 重构）时后端 ConfirmationLedger 签发 {"token", "expires_in_s"}，前端读 c.token 匹配；
- 2fa8245（M3-A 安全重构）后端换成 GrantAuthority，public_view 字段改为 {"confirmation_token", "expires_at"}；
- **前端 agent_console.js 没有跟随改字段**——c.token=undefined → confirmationToken=undefined →
  后端收到空票据 → 403。这就是「确认后一个模块授权成功（后端账本签发了票）、
  另一个模块没票据（前端没把票传回去）」的完整解释。
- 另一关联缺陷：renderConfirmBar 倒计时读 c.expires_in_s（不存在）→ 永远显示默认 300s，不反映真实过期。

修复（src/ui/v5/js/agent_console.js）：
- authorize()：confirmationToken: c.confirmation_token || c.token || ''
- renderConfirmBar()：token 与 left 计算对齐 expires_at 绝对时间戳（兼容旧字段）

#### 第二轮补测证据（全部真实浏览器）
1. **真窗口级全屏**（CDP Browser.setWindowBounds windowState=fullscreen）：
   viewport 2560×1600 → canvas 1493×624 同步、aspect 2.393；恢复 normal 后 2.402、mesh 12 保留 ✅
2. **服务不可用**（CDP Network.emulateNetworkConditions offline）：
   点刷新 → 空态显示「任务列表读取失败：网络异常或服务不可用。请确认工作站服务已启动（端口 8000），
   然后重试」+「刷新重试」按钮 ✅；恢复在线后列表 50 行正常 ✅
3. **§三 工作台流程条刷新恢复缺口修复**：历史重放不触发 onTask → 流程条停留"示意流程"。
   修复：agent_console.js 重放最近 plan_card 的 task_id → startPolling → onTask 链路恢复。
   实测刷新后：徽标「真实计划 · 0/4 步 · 待您确认」、两个待确认步骤 waiting 高亮、
   任务 ID/待授权徽标/凭据恢复条一致 ✅
4. **§二 多确认链完整执行**（真实分割 task_20261117_181633_fc3ac45e）：
   - 点击授权(segment) → 修复后票据正确传递 → segment running → succeeded ✅
   - 第二确认点自动出现（collect，8:38 倒计时=真实 expires_at）→ 点击 → collect running ✅
   - 最终 4/4 全部 succeeded、COMPLETED、QC PASS、verify ok=true teeth=14 ✅
5. **工作台最终态一致性**：流程条「真实计划 · 4/4 步」全已完成、任务徽标「已完成」、
   kvQc=PASS、确认条消失 ✅ 前后端状态完全一致
6. **连点竞争**：票据消费后确认条消失，再次点击无按钮可点（DOM 层防护）；
   authorize() 内 state.authorizing 双保险（代码路径）✅

#### 回归
342 passed（161s）exit 0。修改仅前端 agent_console.js 两处字段对齐 + 会话恢复轮询，
无后端改动。HEAD 68ec5f0 未动。

#### 十项验收标准对照
1. 缺确认/授权引导 ✅（F2 errorHint + 确认条说明 + tasks.html 授权说明条）
2. 确认/票据/授权/执行一致 ✅（9.6-4 全链实测，双票据消费正确）
3. 工作台流程图真实 ✅（9.6-3 刷新恢复 + 9.6-5 完成态）
4. 全屏/退出全屏 ✅（真窗口级全屏实测 + Esc 由浏览器原生处理 + fullscreenchange 同步）
5. 看板娘拖动 ✅（9.3-F5 拖动/锁定/恢复全实测）
6. 全系统交互归属 ✅（9.3-F6 16 页清单）
7. 无静态模拟数据 ✅（流程条示意态已明示标注；其余数据全部 /api/* 真实端点）
8. 失败/等待/成功前后端一致 ✅（9.6-4/5 + 离线场景）
9. 真实浏览器完整流程 ✅（分割任务从 chat 到 COMPLETED 全程 UI 操作）
10. 全量回归 ✅（342 passed × 2 轮）

## 十、P1 专项：全系统交互完整性与用户体验验收（2026-11-17 20:11-20:50）

前置状态：HEAD 68ec5f0 未动，116 行未提交修改全保护；:8000 服务持续运行（PID 43880，
另有同批启动的 40656 venv 实例——双 run.py 历史遗留，未重启生产服务）。

### 10.1 P1-01 看板娘拖动（最高优先级）✅ 全场景真实验证

真鼠标（CDP Input.dispatchMouseEvent 受信事件）全场景：
- 自由拖动 300/400px ✅，位置 localStorage 持久化 ✅
- 边界钳制：左上越界 → (0,0)；右下越界 → (maxX,maxY) 恰好贴边 ✅
- 死区点击区分：头栏 3px 微动 → 不算拖动；catcher 点击 → 正常导航 character.html ✅
- Character 页 T14 抑制全局层 ✅；返回 workbench 位置 (2266,1017) 精确恢复 ✅
- 拖动后不误触发点击（path 不变）✅
- 图钉锁定/解锁 ✅（P0 已验）；触摸 Pointer Events：实现用 pointerdown/move/up 原生支持 ✅

**新发现问题与修复**：
1. 看板娘（z-index 984）拖到顶栏会盖住灵动岛（z-index 70）使其不可点。
   修复 shell.js：拖动范围与恢复位置均避开灵动岛区域（topSafe = island.bottom + 8）。
   验证：拖向顶栏被钳在 y=70（islandBottom=62），elementFromPoint 确认灵动岛恢复可点 ✅
2. 已终态任务的会话刷新后，历史重放的旧"等待授权"恢复条仍然显示，诱导用户对已完成任务
   重新确认。修复 agent_console.js：轮询发现终态时撤下 resumeBar。验证：已完成任务刷新后
   无恢复条、徽标"已完成" ✅
截图证据：reports/dsh_takeover_003/p1/P1-01_char_dock_final.png

### 10.2 P1-02 全系统交互审计 ✅（真实点击验证，非 DOM 断言）

| 页面 | 验证交互 | 结果 |
|---|---|---|
| qc | 重新质检按钮 | PASS 徽标 + 3 类检查刷新 ✅ |
| artifacts | STL 类型筛选 | 14 张 STL 卡片、active 态同步 ✅ |
| cases | 下颌筛选 | active 态 + 68 行列表 ✅ |
| knowledge | BM25 检索 | 5 hits 真实文档结果（同步等待 ~15s，"正在经 Agent 调用…"加载态）✅ |
| settings | model tab | 面板切换 + VLM 真实状态（:8010 模型版可用）✅ |
| delivery | qc tab | tab active + iframe 装载 + URL 同步 ✅ |
| tasks | failed 筛选 | 列表过滤 ✅ |
| overview | 数据摘要按钮 | modal 弹出「由 /api/v5/stats 真实统计即时生成」✅ |
| character | 测试按钮 | 点击 EXECUTING 注入后被真实快照（WAITING_CONFIRMATION）覆盖——真实状态源优先的正确行为；快照源于历史遗留的 10 个 WAITING 任务记录（保留不删）✅ |
| segment | 无文件时 planBtn | disabled 阻止空提交 ✅ |
| missing | 空输入加载 | 明确警示文案（分割完成但未检出牙齿，需人工复核）✅ |

### 10.3 P1-03 流程可视化多任务类型 ✅

| 任务类型 | 实测流程条 |
|---|---|
| 病例查询 | 1 步 inspect:succeeded（非分割模板）✅ |
| QC 检查 | 2 步 inspect→qc succeeded ✅ |
| 失败任务 | segment:failed + collect/qc/verify skipped，每步展示真实错误
  「输入文件不存在：…NO_SUCH_P1B.obj」+「前置步骤失败，计划中止」，无恢复条误导 ✅ |
| 分割（P0 已验） | segment→collect→qc→verify 全链双票据 ✅ |

### 10.4 P1-04 三维工作站 ✅

- 旋转（Trackball 相机方向 -40.2,-95.2 变化）✅；缩放（wheel 21.2→19.5）✅
- 单牙隐藏/恢复（FDI 11）✅；重置视角（110.3 恢复）✅
- 病例切换（14 颗→12 颗下颌）canvas 同步 aspect 2.264 ✅
- STL 有效性：681584 = 84+13630×50 精确匹配（真二进制 STL）✅；manifest 14/14 success ✅
- **普通模式显示空间优化**：用户"结果区域过小"问题——发现 liquid.css:738 覆盖 app.css 的
  viewer-grid（264/340px 侧栏+240px 底部条）。同步收窄两侧栏（232/300）与底部条（170），
  stage 61.3%×48.1%（原 58.5%×43.3%）。截图：p1/P1-04_viewer_layout.png ✅

### 10.5 P1-05 用户引导与异常 ✅

- 不存在病例链接 → toast「病例 NO_SUCH_SAMPLE_P1 不存在或已删除；已显示默认病例…」（新增引导）✅
- 分割页无文件 → planBtn disabled + 拖入提示 ✅
- 缺牙分析空输入 → "分割完成但未检出牙齿，需人工复核" 明确警示 ✅
- 失败任务步骤级错误展示 ✅（10.3）
- QC 页无数据 → 四态计数（0 项）不伪装 ✅

### 10.6 回归
342 passed（261.8s）exit 0。修改文件：shell.js（拖动钳制）、agent_console.js（终态撤恢复条）、
viewer.html（缺病例 toast）、liquid.css+app.css（viewer 布局）。HEAD 68ec5f0 未动、未提交。

### 10.7 尚存与说明
- 双 run.py 进程（43880 系统 python 持 :8000 + 40656 venv）为 17:10 同批启动的历史遗留；
  不重启生产服务（工程保护），建议用户择机重启为 venv 单实例。
- 10 个历史 WAITING_FOR_CONFIRMATION 任务记录（11-14~11-17 测试残留）保留不删；
  Character 测试面板注入会被其真实快照覆盖（真实状态源优先，符合设计）。
- 知识库检索同步等待 ~15s（经 Agent chat 链），有加载态提示，可接受。
