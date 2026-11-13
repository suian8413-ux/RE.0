# M3-C Agent 调用链 E2E 报告

- **依据**：计划书 §5.6（M3-C 验收标准）
- **脚本**：`m3c_isolated/tests/run_all.py`（104 项断言）
- **样本准备**：`m3c_isolated/prepare.py`
- **日志**：`m3c_isolated/logs/tests.log`、`tests.json`
- **执行日期**：2026-11-08
- **结论**：**104 PASS / 0 FAIL**

---

## 1. 测试环境

| 项 | 值 |
|---|---|
| 仓库 | `D:\RE.0_imaging_migration`（隔离 worktree） |
| 分支 | `feature/v5-imaging-migration` |
| 起点 HEAD | `5851eb5`（M3-B 完成） |
| Python | `D:\RE.0\.venv\Scripts\python.exe` |
| 隔离根 | `m3c_isolated/`（独立 output / 独立 SQLite） |
| 产物库 | `m3c_isolated/db/m3c_test.sqlite3`（5 条真实产物记录） |
| 样本 | 合成圆环 `synthetic_arch.stl`（6144 顶点 / 2048 面）+ 2 个预置产物目录 |
| 执行方式 | 真实 `V5Agent.handle()` / `confirm_and_continue()` / `replan_and_execute()` |
| 是否 Mock | **无**。授权走真实 `GrantAuthority`，产物读真实 SQLite 与真实文件 |

样本来源全部为「公开非患者数据 / 隔离合成几何」，
`dental_semantics = NOT_VERIFIED`，`sample_kind = synthetic`。

---

## 2. 覆盖矩阵（§5.6 九条要求 → 断言）

| §5.6 要求 | 覆盖断言 | 结果 |
|---|---|---|
| Agent 能正确理解医学影像意图 | S1-3/4/5、S2-2/6、S3-2、S4-2/3/4、S5-*、S10-2、C-1~C-7 | 全 PASS |
| 能正确引用文件 | S1-5（上下文文件）、S10 系列（显式路径）、C-11（样本继承） | 全 PASS |
| 能正确收集参数 | S4-2/3/4/5（jaw / mode）、S5-*（缺参澄清） | 全 PASS |
| 能选择正确工具 | S1-4、S2-2、S3-2、S3-8、S6-6、S10-2 | 全 PASS |
| 能通过统一授权机制执行 | S3-5/6/7、S6-1/2/5、S7-3/4/4b/4c、S8-7、S9-5、S3b-1~6 | 全 PASS |
| 能正确处理取消、失败、重复操作 | S9-1~5（取消/重放）、S10-3/4/5（失败） | 全 PASS |
| 能反馈真实结果 | S1-6/7、S2-4/5、S6-7~11、S10-9/10 | 全 PASS |
| 不会虚构成功 | S3-11（未确认无落盘）、S10-3/4/5/7、S10-9（FAIL 不报 PASS） | 全 PASS |
| 不会丢失基础对话能力 | B-1~B-7（含 21 个工具能力清单） | 全 PASS |
| **十类场景全部通过** | S1~S10 + S3b + C + B | 全 PASS |

---

## 3. 逐套件结果

| 套件 | 断言数 | PASS | FAIL |
|---|---|---|---|
| S1 上传文件后识别下一步 | 7 | 7 | 0 |
| S2 识别上下颌 | 6 | 6 | 0 |
| S3 自动分割（高风险暂停） | 11 | 11 | 0 |
| S3b 多确认计划推进顺序 | 6 | 6 | 0 |
| S4 指定颌位与分割模式 | 5 | 5 | 0 |
| S5 缺少必要参数 | 7 | 7 | 0 |
| S6 确认高风险操作 | 11 | 11 | 0 |
| S7 普通肯定词无正式授权 | 10 | 10 | 0 |
| S8 修改已确认参数 | 8 | 8 | 0 |
| S9 取消任务与重复确认 | 5 | 5 | 0 |
| S10 执行失败与恢复 | 10 | 10 | 0 |
| C 连续对话与上下文切换 | 11 | 11 | 0 |
| B 基础对话能力 | 7 | 7 | 0 |
| **合计** | **104** | **104** | **0** |

---

## 4. 关键证据（真实落盘，非文案）

| 证据 | 内容 | 证明什么 |
|---|---|---|
| `output/_exports/artifacts_*.zip` | 12017 B，5 个条目，含 `glb/tooth_31.glb`、`stl/tooth_31.stl` | 高风险操作**真的执行**了，产物可解开验证 |
| `output/m3c_ok/agent/viewport_manifest.json` | 由 `collect` 真实生成 | 视口结果来自后端真实计算，不是前端伪造 |
| `db/m3c_test.sqlite3` | 5 条 artifact 记录（含 sha256 / size） | READ 类工具读的是真实数据 |
| output_dir 不存在（S3-11） | 未确认前磁盘无产物 | 「已暂停」不是嘴上说的 |
| `audit_log()` 采样 | `issue → reject → consume → reject` | 攻击尝试与正常消费都可回溯 |
| QC 输出 | `QC 未通过（FAIL）：output/agent/renders/：缺失` | 真实 QC 结果被如实转述，未包装成 PASS |

---

## 5. 回归（不破坏既有能力）

| 阶段 | 内容 | 结果 | 日志 |
|---|---|---|---|
| M3-B | 工具接入安全测试（14 类 + 契约 + 回归） | **76/76 PASS** | `m3c_isolated/logs/reg_m3b.log` |
| M3-A | 八项 P0 安全根因回归 | **7/7 PASS** | `m3c_isolated/logs/reg_m3a.log` |
| M3-A | HTTP 路由层（下载攻击 / 确认票据 / 对话能力 / 导入） | **4/4 PASS** | `m3c_isolated/logs/reg_m3a_http.log` |
| M2 | 适配层与数据一致性 | **8/8 PASS** | `m3c_isolated/logs/reg_m2.log` |
| M2 | 浏览器 E2E（真实鼠标事件） | **16/16 PASS** | `m3c_isolated/logs/reg_m2_e2e.log` |
| M1 | 三维视口 E2E（WebGL / 相机 / 材质真实状态） | **46/46 PASS** | `m3c_isolated/logs/reg_m1_e2e.log` |

全部退出码 0。

---

## 6. 首次运行与收敛过程

| 轮次 | 结果 | 主要问题 |
|---|---|---|
| run1 | 89 PASS / 6 FAIL | S4 意图被 jaw 抢走；S6-3 断言大小写笔误；S7-7 同秒导出撞名；C-11 上下文样本未继承；S4-1/2/3 连带失败 |
| run2 | 94 PASS / 1 FAIL | S10-6 断言语义混淆（关注样本 vs 产物登记） |
| run3 | 96 PASS / 0 FAIL | 补 S3b 多确认场景 |
| run4 | 102 PASS / 0 FAIL | 补 S7-4b/4c 审计断言 |
| 最终 | **104 PASS / 0 FAIL** | — |

每次失败均记录于 `m3c_isolated/failure_log.md`（F-M3C-01~14 + T01/T02），
含根因、修复与回归证据；测试自身写错的预期同样记录，未伪装成「实现已修复」。

---

## 7. 本轮未覆盖的内容（明确声明）

| 项 | 原因 | 计划阶段 |
|---|---|---|
| `run_segmentation` 真实长时执行（900s） | 需要真实牙颌样本与 GPU；本阶段的验证目标是「票据放行后确实进入工具执行」，由「未持票 → confirmation_required」与「持票 → 进入工具并返回真实错误/结果」两侧夹逼证明 | M5-A / M5-B |
| 分割算法医学正确性（FDI / Dice / `cut` 模式） | 合成几何不构成医学验证样本 | M5-B |
| 前端五区工作台与视口联动 | 属 M4-D | M4 |
| 双账本合并（`confirmation.py` vs `authorization.py`） | 属 M6 §9.2 | M6 |
| 多进程 / 多实例票据一致性 | 当前账本为进程内单例，跨进程需外置存储 | M6 |

**这些不构成 M3-C 的失败项**——计划书 §5.5 的十类场景不包含上述内容，
但它们必须在后续阶段闭合，已登记在 `failure_log.md` 的风险表。

---

## 8. 结论

M3-C 的验收标准（§5.6 九条 + 十类场景）**全部满足**，关键路径为：

```
自然语言 → 意图（12 类）→ 参数（不猜）→ 计划（确认节点由工具契约决定）
        → 服务端票据 → 统一 Executor 校验并消费 → 真实执行
        → 真实摘要 / 明确失败原因
```

其中「不虚构成功」由三重机制保证：
1. **磁盘证据**（未确认不落盘、导出必有 zip、QC 必报真实项）；
2. **状态机证据**（授权被拒不等于任务失败，失败即停）；
3. **审计证据**（issue / consume / reject / revoke 全记录）。
