# ============================================================
#  可视化问题诊断一键运行脚本（PowerShell 专用）
#  用法: 在项目根目录 D:\RE.0 下运行
#        powershell -ExecutionPolicy Bypass -File scripts\run_diagnose.ps1
#        （或在已打开的 PowerShell 窗口里:  .\scripts\run_diagnose.ps1）
#  如需换样本，修改下面的变量即可
# ============================================================

$CASE  = "0EJBIPTC"
$JAW   = "lower"

$VOXEL   = "data\processed\train\${CASE}_${JAW}_voxel.npy"
$LABEL   = "data\processed\train\${CASE}_${JAW}_label.npy"
$MESH    = "data\raw\train\$JAW\${CASE}_${JAW}.obj"
$JSON    = "data\annotations\$JAW\${CASE}_${JAW}.json"
$MODELPY = "src\train\model.py"
$CKPT    = "models\finetuned\${JAW}_unet_best.pth"

python scripts\diagnose_visualization.py `
    --voxel      $VOXEL `
    --label      $LABEL `
    --mesh       $MESH `
    --json       $JSON `
    --model-py   $MODELPY `
    --checkpoint $CKPT `
    --jaw        $JAW
