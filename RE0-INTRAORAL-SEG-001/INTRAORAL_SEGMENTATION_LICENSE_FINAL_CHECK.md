# INTRAORAL_SEGMENTATION_LICENSE_FINAL_CHECK.md — 许可终审(生产准入硬门槛)

> 日期:2026-11-28 · 全部证据为原文/官方记录直读;本表即适配层 `ADAPTER_LICENSE_STATE` 的依据(见工作树 src/agent/backends/model_adapter.py)。

## 1. 终审结论表

| 候选 | 代码许可 | 权重/SDK 许可 | 训练数据许可 | **生产准入判定** |
|---|---|---|---|---|
| **RE.0 现役 UNet3D** | 项目自有 | 项目自有(权重文件) | **Teeth3DS=CC BY-NC-ND 4.0**(OSF license.txt 原文 19,127B,SHA-256 38762e37…;挑战仓库声明商用联系 contact@udini.ai) | ❌ **不通过**——现役权重商用即违规;基线/科研用途保留 |
| **ToothInstanceNet** | **MIT**(LICENSE 原文) | Google Drive 官方 ckpt,**许可未声明**;issue #8(2026-11-19)第三方问商用、**作者至今未回复** | 期刊版自述自有 600 例训练(未公开);ckpt 实际训练集构成未声明 | ❌ **暂不通过**——代码可商用;权重商用=待作者书面确认;另公开 ckpt 与公开代码不匹配(issue #9,本次实测复现) |
| **Dentbird DLL** | 闭源商业 | 按模块授权(官网明示 DLL/云双形态) | 供应商数据(不涉及训练数据) | 🤝 **待商务**——需评估版、报价、OEM 条款、监管属性;技术对接面已备好 |
| **CHOHOTECH 朝厚** | 闭源商业(云 API) | 合同制(公开开发者文档) | 用户上传数据(驻留地待确认) | 🤝 **待商务+数据出境授权**(任务书 §九.3) |
| **Rechenraum SDK** | 闭源商业 | 评估版可申请 | 不涉及 | 🤝 待商务 |
| Teeth3DS 数据集(评估用途) | CC BY-NC-ND 4.0 | — | — | ✅ 仅限非商业内部评测;**ND:不得把重划分基准集连数据公开分发**(公开名单+代码合规) |

## 2. RE.0 数据来源与许可链(三重证据,全部原文)

1. **内容同一性**:RE.0 1200 扫描与 3DTeethSeg'22 public training split 全集一致;`01F4JV8X_upper.{json,obj}` 与 OSF 官方 sample SHA-256 逐字节一致(本次独立复核:1e27f37f…/f08f5fa0…,与 OSF API 元数据 6567e9c8… 同包)。
2. **许可原文**:OSF xctdy 根目录 license.txt 全文=**Attribution-NonCommercial-NoDerivatives 4.0 International**(下载 19,127B,API 哈希一致)。
3. **官方声明**:挑战仓库 README「non-commercial research and educational purposes under CC BY-NC-ND 4.0. Commercial use requires a separate license; enquiries to contact@udini.ai」。

**后果**:现役权重(在其上训练)继承 NC-ND 约束 → **「当前模型」不是合法的商业生产方案**。合法路径三选一:① udini 商用授权;② 更换训练数据重建自研(需新数据源授权);③ 切换许可干净的外部方案(当前无——见 §3)。

## 3. 本次实测新增的许可发现

- **ToothInstanceNet issue #8 实时进展**:2026-11-19 用户 ku06100-droid 已替我们问了全部商用问题(本地推理/随专有 CAD 分发/微调再分发)——**作者零回复**。RE.0 可在该 issue 附议或直接邮件 Radboud 通讯作者。
- **pymeshlab(GPL-3.0)**:TIN 推理必需(数据装载)。以独立进程/独立 venv 隔离使用不触发闭源分发义务;**不得**将 pymeshlab 链接进 RE.0 闭源分发包。
- **open3d 0.20(MIT)**:仅可视化路径使用,基准环境装了,生产无需。
- 依赖库终审:RE.0 venv 新增包(torch_scatter BSD/pymeshlab GPL/pytorch-lightning Apache 等)全部为**运行时可选组件**,不影响 RE.0 自身交付许可;生产如采纳 TIN 适配器,以子进程隔离。

## 4. 生产准入门槛执行记录(适配层)

- `ADAPTER_LICENSE_STATE`:legacy 登记 commercial_use=False + 原因 + 证据指针;任何适配器未登记即拒绝执行。
- 行为守卫:tests/test_seg_adapter.py 9/9(非商用默认拒绝/显式放行写入 warnings/未知名报错/失败原样上抛);tests/test_model_priority.py 19/19。
- **结论:许可门槛已工程化(代码级),当前无任何候选取得商业生产准入 → 按任务书 §十一.4,不执行生产替换。**
