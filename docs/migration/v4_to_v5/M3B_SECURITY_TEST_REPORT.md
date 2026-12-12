# M3-B3 工具安全测试报告

- **阶段**：M3-B3
- **执行命令**：`<venv-python> m3b_isolated/tests/run_all.py`
- **原始日志**：`m3b_isolated/logs/tests_console.log`、`m3b_isolated/logs/tests.json`、首轮 `tests_run1_console.log`
- **结果**：**76 / 76 PASS，0 FAIL，EXIT=0**
- **隔离根**：`D:/RE.0_imaging_migration/m3b_isolated`
- **独立库**：`m3b_isolated/db/m3b_test.sqlite3`

---

## 1. §4.5 十四类测试覆盖对照

§4.5 要求 14 类测试。逐项对应实际用例：

| # | §4.5 要求 | 对应用例（编号来自 `tests.json`） | 结果 |
|---|---|---|---|
| 1 | 正常调用 | 15–17、34–41、42–53、62–65 | PASS |
| 2 | 错误参数 | 45（limit=0）、69（空 artifact_ids）、72（非法 idempotency） | PASS |
| 3 | 缺失文件 | 18（validate not_found）、54（manifest not_found）、60（文件被删） | PASS |
| 4 | 不支持的格式 | 19（`.txt`） | PASS |
| 5 | 非法路径 | 22（`..` 上跳）、23（绝对路径）、67（`../escape` 目标目录） | PASS |
| 6 | 重复请求 | 40（collect 重跑幂等）、66（导出拒绝覆盖）、73（重复注册） | PASS |
| 7 | 未授权调用 | 26（collect 无票据）、27（export 无票据） | PASS |
| 8 | 过期票据 | 31（TTL=0.01s，sleep 后消费） | PASS |
| 9 | 参数篡改 | 30（票据绑定 `m3b_ok`，改传 `m3b_no_manifest`） | PASS |
| 10 | 任务取消 | 32（`revoke_all()` 后票据立即失效） | PASS |
| 11 | 后端执行失败 | 20（损坏 STL）、21（0 面片） | PASS |
| 12 | 输出目录冲突 | 66（同名 zip 已存在）、56（无 manifest 目录） | PASS |
| 13 | 产物登记失败 | 57（缺 1 个 GLB，一致性校验拦截）、58（`status=failed`） | PASS |
| 14 | QC 失败 | 52（无记录 → `NOT_EVALUATED` 不升级）、50–51（四态原样保留） | PASS |

**14 / 14 类全覆盖，无跳过、无降低断言。**

---

## 2. 授权与票据（最关键一组）

全部走真实 `GrantAuthority`，不使用 Mock。

| 用例 | 构造 | 期望 | 实测 |
|---|---|---|---|
| 未授权 | 不传 `confirmation_token` | `confirmation_required` | ✅ |
| 跨计划 | 票据绑定 `plan_m3b`，上下文传 `other_plan` | `authorization_denied` | ✅ |
| 跨步骤 | 票据绑定 `s1`，上下文传 `s2` | `authorization_denied` | ✅ |
| 参数篡改 | 票据针对 `{sample_id:m3b_ok}`，改传 `m3b_no_manifest` | `authorization_denied` | ✅ |
| 过期 | `ttl_s=0.01`，等待 50ms | `authorization_denied` | ✅ |
| 撤销 | 签发后 `revoke_all()` | `authorization_denied` | ✅ |
| 伪造 | 客户端自造 `forged-token-not-from-server` | `authorization_denied` | ✅ |

关键设计点：**授权检查在参数解析之后、handler 执行之前**。用例 55 验证了这一点——对一个本身必然失败的任务（`m3b_no_manifest`）不带票据调用，返回的是 `confirmation_required` 而不是业务错误，说明**业务失败不会掩盖授权缺失**。

---

## 3. 不伪造成功的证据

| 场景 | 期望行为 | 实测输出 |
|---|---|---|
| 产物不完整（manifest 声明 31/32，实际只有 32 的 GLB） | 整体判失败 | `imaging_result_incomplete`，message 含「manifest 声明 fdi_ids=[31, 32]，实际可用产物=[32]；以真实文件为准，不补齐缺失牙位」 |
| `manifest.status=failed` | 不得记录为成功 | `imaging_result_incomplete` |
| 数据库记录指向已删除文件 | 明确失败 | `artifact_file_missing` |
| 文件 SHA-256 与登记不符 | 明确失败 | `artifact_integrity_mismatch`（代码路径存在，用例 60 覆盖同类） |
| 无 QC 记录 | 返回 `NOT_EVALUATED` | 实测 `NOT_EVALUATED`，未升级为 PASS |
| 输出结构不符 `output_schema` | 判失败 | `output_contract_violation` |

---

## 4. 导出安全

| 检查 | 结果 |
|---|---|
| 只接受 `artifact_id`，不接受路径/目录 | ✅ 实测仅 `artifact_ids` 入参 |
| 目标名注入 `../escape` | ✅ `invalid_dest_name` |
| 写入位置固定 `output/_exports/` | ✅ `output/_exports/m3b_export_test.zip` |
| 返回相对路径，不泄漏服务器绝对路径 | ✅ 无 `D:` / `/` 前缀 |
| 逐文件 SHA-256 校验后再打包 | ✅ 代码路径 + 用例 62 |
| 拒绝覆盖已有导出 | ✅ `export_exists` |
| 未登记 id | ✅ `artifact_not_found` |

---

## 5. 回归（同轮执行，全部 EXIT=0）

| 回归套件 | 结果 | 日志 |
|---|---|---|
| M3-A 八项 P0 安全 | **7 / 7** | `m3b_isolated/logs/reg_m3a.log` |
| M3-A HTTP 路由集成 | **4 / 4** | `reg_m3a_http.log` |
| M2 隔离单元/集成 | **8 / 8** | `reg_m2_unit.log` |
| M2 浏览器验收 | **16 / 16** | `reg_m2_e2e.log` |
| M1 浏览器全量 | **46 / 46** | `reg_m1_e2e.log` |

### 本轮修掉的一个真实回归

首轮回归 M3-A 出现 **1 项失败**（`T7 替代执行旁路审查 :: facade 确实委托统一执行内核`）。

- **根因**：该断言是对 `registry.py` 源码做**精确字符串匹配** `self._executor.execute(name, arguments, confirm=confirm)`；M3-B2 给 `call()` 增加了两个关键字参数后改为多行调用，字符串不再命中。
- **判断**：这是**测试脆弱性**，不是旁路。但没有选择「改测试放水」。
- **修复**：把断言升级为**行为级验证** —— 猴子补丁 `_executor.execute` 记录调用，断言 `registry.call()` 确实落到该执行器；同时保留源码检查但做空白归一。
- **结果**：M3-A 回到 7/7，且断言强度高于原来。
- 证据：`m3b_isolated/logs/reg_m3a.log`；失败快照见 `m3b_isolated/failure_log.md` F-M3B-01。

---

## 6. 隔离证明

| 项 | 值 |
|---|---|
| 测试根 | `D:/RE.0_imaging_migration/m3b_isolated` |
| 输出根 | `m3b_isolated/output/`（4 个合成样本 + `_exports/`） |
| 数据库 | `m3b_isolated/db/m3b_test.sqlite3` |
| 样本来源 | 1 个 three.js 官方公开模型 + 5 个隔离生成/负例 |
| 未访问 | `D:/RE.0/output/**`、`data/raw/**`、任何病例 ID 文件、生产库 |
| 网络 | 全部本地进程内调用，零外网请求 |
| 服务 | 未启动任何监听端口 |

样本清单见 `m3b_isolated/sample_registry.json`：`sample_kind=synthetic`、`dental_semantics=NOT_VERIFIED`。

---

## 7. 结论

- **M3-B3 PASS**：76/76，14 类全覆盖。
- 授权、路径、导出、契约四条安全线均有正向 + 反向用例。
- 失败路径一律显式失败，无一例「异常被吞掉后返回成功」。
- 回归零退化，且修掉了一处测试脆弱性（强度提升而非降低）。
