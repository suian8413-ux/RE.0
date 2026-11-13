# M3-B 失败记录

原则：失败不删除、不改写，只追加。每条记录失败现象、定位过程、根因、修复方式、回归结果。

| 编号 | 阶段 | 现象 | 根因 | 修复 | 回归 |
|---|---|---|---|---|---|
| F-M3B-01 | M3-B3 回归 | M3-A 安全测试 6/7，`T7 替代执行旁路审查 :: facade 确实委托统一执行内核` 失败 | 该断言对 `registry.py` 源码做精确字符串匹配，M3-B2 给 `ToolRegistry.call()` 增加两个关键字参数后调用改为多行，字符串不再命中 | 不降低断言：改为**行为级验证**（猴补丁 `_executor.execute` 记录调用后断言确实落到执行器）+ 源码检查做空白归一 | M3-A 回到 7/7（`logs/reg_m3a.log`） |
| F-M3B-02 | 样本生成 | `tee: m3b_isolated/logs/prepare.log: No such file or directory` | `tee` 在脚本创建 `logs/` 之前执行 | 先 `mkdir -p m3b_isolated/logs` 再重定向 | 生成成功 6 输入 + 4 预置样本（`logs/prepare.log`） |
| F-M3B-03 | M3-B3 用例 | `collect_imaging_result 需确认 + 非 pure 幂等` 失败，实测 `idem=idempotent` | **测试预期写错**：`collect` 扫描已存在文件并按内容哈希生成 `artifact_id`，重复执行结果相同，本质是幂等的；只有 `export` 每次落新 zip 才是 `non_idempotent` | 修正断言为每个工具各自的正确值（collect=idempotent，export=non_idempotent），未放宽判定 | 76/76 |
| F-M3B-04 | M3-B3 用例 | `导出文件真实存在` 失败 | **测试路径写错**：`zip_rel_path` 相对 `m3b_isolated`，用例却拼到仓库根 | 改为 `ISO / zip_rel_path` | 76/76 |
| F-M3B-05 | M3-B2 实现 | 编写用例时发现 `ToolRegistry.call()` 只接受 `confirm`，无法传票据，影像高风险工具在 facade 路径下必然 `confirmation_required` | M3-A 只改了执行器签名，遗漏兼容 facade 的透传 | `ToolRegistry.call()` 增加**仅关键字** `confirmation_token` / `grant_context`，默认 `None`，既有 3 个位置参数与语义不变 | M3-A 7/7、M2 8/8 回归通过 |

## 说明

- F-M3B-01 / 03 / 04 均为**测试侧缺陷**，修复后断言强度不降反升（01 由字符串匹配升级为行为验证）。
- F-M3B-05 是**实现侧真实缺口**：若不修，票据授权路径只能走 `_executor.execute` 私有入口，V4 兼容 facade 会退化为「高风险工具永远不可用」，属于功能性缺陷而非安全问题。
- 未出现「删除失败用例」「降低断言阈值」「吞异常换全绿」的情况。
