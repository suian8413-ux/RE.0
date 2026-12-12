@echo off
rem ============================================================
rem  1.3/1.4 参数标定一键运行脚本（回缩 r x 软传播 sigma 扫描）
rem  用法: 在项目根目录 D:\RE.0 下运行
rem        scripts\run_calibrate.cmd
rem  如需换样本/参数网格，修改下面的变量或追加 CLI 参数
rem ============================================================
setlocal

set CASE=0EJBIPTC
set JAW=lower

set VOXEL=data\processed\train\%CASE%_%JAW%_voxel.npy
set MESH=data\raw\train\%JAW%\%CASE%_%JAW%.obj
set JSON=data\annotations\%JAW%\%CASE%_%JAW%.json
set MODELPY=src\train\model.py
set CKPT=models\finetuned\%JAW%_unet_best.pth

python scripts\calibrate_erosion.py --voxel %VOXEL% --mesh %MESH% --json %JSON% --model-py %MODELPY% --checkpoint %CKPT% --jaw %JAW%

endlocal
