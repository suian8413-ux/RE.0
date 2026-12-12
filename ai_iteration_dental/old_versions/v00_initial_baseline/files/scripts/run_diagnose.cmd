@echo off
rem ============================================================
rem  可视化问题诊断一键运行脚本（cmd 专用）
rem  用法: 在项目根目录 D:\RE.0 下运行
rem        scripts\run_diagnose.cmd
rem  如需换样本，修改下面的变量即可
rem ============================================================
setlocal

set CASE=0EJBIPTC
set JAW=lower

set VOXEL=data\processed\train\%CASE%_%JAW%_voxel.npy
set LABEL=data\processed\train\%CASE%_%JAW%_label.npy
set MESH=data\raw\train\%JAW%\%CASE%_%JAW%.obj
set JSON=data\annotations\%JAW%\%CASE%_%JAW%.json
set MODELPY=src\train\model.py
set CKPT=models\finetuned\%JAW%_unet_best.pth

python scripts\diagnose_visualization.py --voxel %VOXEL% --label %LABEL% --mesh %MESH% --json %JSON% --model-py %MODELPY% --checkpoint %CKPT% --jaw %JAW%

endlocal
