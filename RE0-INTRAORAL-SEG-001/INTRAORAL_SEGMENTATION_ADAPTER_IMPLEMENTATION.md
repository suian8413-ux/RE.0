# INTRAORAL_SEGMENTATION_ADAPTER_IMPLEMENTATION.md — 适配层实施记录

> 位置:工作树 `D:\RE.0_seg_adapter`(分支 `feature/v5-intraoral-seg-adapter-001`,基于 HEAD 68ec5f0;**未提交、未合并**——按任务书 §九「不擅自提交推送合并」保留为待审工作区)。主树 149 条其他 AI 未提交修改零触碰(适配面文件 qc.py/imaging_tools.py/project_tools.py/predictor.py 均为其修改中文件,已避让)。

## 1. 交付物(4 文件)

| 文件 | 内容 |
|---|---|
| `src/agent/backends/model_adapter.py`(新增) | 适配器 Protocol(契约=落盘成对 tooth_<FDI>.stl/.glb+返回溯源)+ **许可白名单 `ADAPTER_LICENSE_STATE`**(legacy 登记非商用+原因+证据)+ 显式路由 resolve_adapter(默认 legacy;未知名报错,禁静默回退)+ 生产准入 assert_production_allowed(RE0_SEG_ALLOW_NONCOMMERCIAL=1 才放行非商用,写入 warnings) |
| `src/agent/backends/segmentation.py`(改) | 路由分支接入(resolve→许可门→adapter.segment→AdapterError 包装为 SegmentationBackendError 原样上抛);manifest.model=适配器声明或 legacy 自研,禁伪装 |
| `src/agent/schemas.py`(改) | SegmentationRequest 增可选 `model: str = ""`(向后兼容) |
| `tests/test_model_priority.py`(改写) | 来源白名单语义:legacy 路由不变/未知适配器报错/外部推理框架零引用/**许可白名单与非商用拒绝守卫**/溯源禁伪装 |

新增行为回归 `tests/test_seg_adapter.py`(9 项:legacy 默认保持/许可硬门拒绝/显式放行+溯源+warnings/成对产物登记/未知报错/失败上抛)。

## 2. 验证

- 守卫 test_model_priority.py:**19/19**;行为 test_seg_adapter.py:**9/9**
- legacy 回归:agent_tools 2/2、auto_jaw_backend 4/4、jaw_interface 5/5、state_vocab 17/17、missing_engine 18/18、missing_pipeline 12/12、tool_executor_v5 27/27、v431_execution 18 项、v5_agent_core 11/11、crown_input/propagation/split_export/postprocess 全绿
- 全量测试清单中 7 个失败(qc_module/task_store/task_planner/intent_routing/router_safety/v5_brain_engine/central_intel_tools)经 HEAD 版文件替换法实证为 **HEAD 既有问题**(依赖其他 AI 未提交修复或 output/ 运行时数据),与适配层无关

## 3. 设计要点(与 INTEGRATION 报告一致)

- 适配器不依赖 src/inference(分割核心红线);TIN/商业 DLL 以**独立子进程**运行(各自运行时,GPL 组件进程隔离)
- GPU 治理接入点:适配器内 acquire/release,model_id 注册新峰值常量
- 路由:env `RE0_SEG_MODEL` 或请求字段,显式选择,禁静默 fallback
- 下游零改动:登记/QC/缺牙/导出/viewport 均只依赖磁盘产物契约

## 4. TIN 适配器状态

框架就绪,真实适配器**未实现**——前置=TIN 生产准入(ckpt 修复+许可确认),避免为未达标候选写死实现。接入时按既定清单(子进程+FDI 映射+坐标系校验+SHA-256 登记)预计 1-2 周。
