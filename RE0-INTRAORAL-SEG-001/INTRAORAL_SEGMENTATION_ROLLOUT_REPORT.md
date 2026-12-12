# INTRAORAL_SEGMENTATION_ROLLOUT_REPORT.md — 灰度与切换报告

> 结论:**未进入灰度/切换阶段**(无候选通过生产准入;任务书 §十一.4)。本文档登记已就绪的切换机制与解除阻塞后的执行清单。

## 1. 已就绪的切换机制(代码级,工作树待审)

1. **显式路由**:`RE0_SEG_MODEL` 环境变量/请求字段;默认 legacy;未知名报错不回退(test_seg_adapter 验证);
2. **许可白名单**:`ADAPTER_LICENSE_STATE`+`assert_production_allowed`——非商用适配器默认拒绝,显式放行必留痕(manifest.warnings+noncommercial_adapter 标记);
3. **溯源**:manifest.model.source/path/sha256/adapter,禁伪装 RE0_SELF_TRAINED(守卫锁定);
4. **失败语义**:适配器失败→SegmentationBackendError 原样上抛,无静默降级(任务书 §五「禁止静默 fallback」工程化);
5. **回滚**:路由切回 legacy=一行配置;旧权重/产物/历史零改动。

## 2. 解除阻塞后的灰度清单(准入即执行)

| 步骤 | 内容 | 通过标准 |
|---|---|---|
| 1 影子模式 | 新模型对 38 基准病例+10 例生产上传双跑,diff 报告 | 新模型 B-IoU/实例 F1 ≥ 基线且部分弓层显著优 |
| 2 隔离全链 | 适配器经真实 backend.run 走 collect/QC/登记/导出 | QC 质量门通过率≥基线 |
| 3 历史回放 | 5 例历史病例重跑+人工比对三维工作站显示 | 无下游破坏 |
| 4 异常测试 | 超时/坏网格/许可拒绝/未知模型名 | 全部显式报错无静默 |
| 5 稳定性 | 连续 50 例批量 | 失败率<1%,显式状态 |
| 6 灰度切换 | RE0_SEG_MODEL 默认值切换(需用户对「重启共享 8000 服务」单独授权) | 任务书 §七 |

## 3. 当前需要用户决策的事项(暂停项,任务书 §十一)

1. **供应商接触**(三选一或多选):Dentbird 评估版 / 朝厚 X-ZH-TOKEN+数据出境批准 / Rechenraum 评估版——阻塞项清单见 CANDIDATE_COMPARISON §4;
2. **TIN 许可推进**:附议 issue #8 或邮件 Radboud(问 ckpt 匹配版本+商用授权);
3. **udini 授权决策**:是否为现役模型的商用合法性购买授权(否则 legacy 商用定位必须调整);
4. **合规裁决**:在获得合法方案前,现役模型「有标注域」继续服务的商业边界(法务口径);
5. (可选,无许可争议)批准将工作树的 QC 质量门+警告透传合并进生产(需与 qc.py 其他 AI 修改协调)。
