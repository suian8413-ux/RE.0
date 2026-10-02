"""
Flask 后端服务器：为 teeth_viewer_web.html 提供所有 API。

文件路径: src/server/app.py
作用: 接收 UI 上传的牙齿 3D 模型，调用推理模块，返回分割结果
新增文件
依赖: flask, src.inference.predictor, src.utils.paths
"""

import os
import sys
import shutil
import tempfile
import platform

from flask import Flask, request, jsonify, send_from_directory, send_file

# ── 路径设置 ─────────────────────────────────────────────
_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
_SRC_DIR = os.path.dirname(_THIS_DIR)
_PROJECT_ROOT = os.path.dirname(_SRC_DIR)
for _p in (_PROJECT_ROOT, _SRC_DIR):
    if _p and _p not in sys.path:
        sys.path.insert(0, _p)

from utils.paths import OUTPUT_DIR, SRC_DIR
from inference.predictor import predict_single, predict_single_enhanced, load_model

# ══════════════════════════════════════════════════════════
#  Flask 应用初始化
# ══════════════════════════════════════════════════════════

app = Flask(__name__, static_folder=None)
app.config["MAX_CONTENT_LENGTH"] = 200 * 1024 * 1024  # 200 MB

# 全局模型（启动时预加载）
_model = None
_device = None


def get_model():
    """获取全局模型单例。"""
    global _model, _device
    if _model is None:
        _model, _device = load_model("lower")
    return _model, _device


# ══════════════════════════════════════════════════════════
#  页面路由
# ══════════════════════════════════════════════════════════

@app.route("/")
def index():
    """健康检查 + 重定向到查看器。"""
    return jsonify({"status": "ok", "message": "Teeth Segmentation Server"})


@app.route("/viewer")
def viewer():
    """返回 3D 查看器页面。"""
    html_path = os.path.join(SRC_DIR, "ui", "teeth_viewer_web.html")
    if not os.path.exists(html_path):
        return "HTML 文件不存在", 404
    return send_file(html_path, mimetype="text/html")


# ══════════════════════════════════════════════════════════
#  核心 API
# ══════════════════════════════════════════════════════════

@app.route("/segment", methods=["POST"])
def segment():
    """接收上传的牙齿模型文件，执行 AI 分割，返回牙齿列表。

    请求: multipart/form-data
        - file: .obj / .stl / .ply 文件
        - jaw_type: 'lower' 或 'upper'

    返回: JSON
        - code: 0=成功, 1=失败
        - teeth: [{name, glb_url}, ...]
        - sample_name: 样本名称
        - msg: 错误信息（失败时）
    """
    # 参数校验
    if "file" not in request.files:
        return jsonify({"code": 1, "msg": "未上传文件"}), 400

    file = request.files["file"]
    if not file.filename:
        return jsonify({"code": 1, "msg": "文件名为空"}), 400

    jaw_type = request.form.get("jaw_type", "lower")
    if jaw_type not in ("lower", "upper"):
        return jsonify({"code": 1, "msg": "jaw_type 必须是 lower 或 upper"}), 400

    # 当前仅支持下颌
    if jaw_type == "upper":
        return jsonify({"code": 1, "msg": "上颌模型暂未训练，目前仅支持下颌"}), 400

    # 保存上传文件到临时目录
    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in (".obj", ".stl", ".ply"):
        return jsonify({"code": 1, "msg": f"不支持的文件格式: {ext}"}), 400

    tmp_dir = tempfile.mkdtemp(prefix="teeth_upload_")
    tmp_path = os.path.join(tmp_dir, f"input{ext}")
    file.save(tmp_path)

    try:
        model, device = get_model()

        # 推理
        results = predict_single(
            file_path=tmp_path,
            jaw_type=jaw_type,
            model=model,
            device=device,
        )

        if not results:
            return jsonify({
                "code": 1,
                "msg": "未检测到任何牙齿，请检查文件是否正确",
            })

        # 找到输出目录（results 里的 glb_path 都在同一目录下）
        sample_dir = os.path.dirname(results[0]["glb_path"])
        sample_name = os.path.basename(sample_dir)

        # 构建返回数据
        teeth = []
        for r in results:
            # glb_url 是相对于 output/ 的路径
            glb_rel = os.path.relpath(r["glb_path"], OUTPUT_DIR)
            glb_url = "/output/" + glb_rel.replace("\\", "/")
            teeth.append({
                "name": r["name"],
                "glb_url": glb_url,
            })

        return jsonify({
            "code": 0,
            "teeth": teeth,
            "sample_name": sample_name,
            "msg": f"分割完成，共 {len(teeth)} 颗牙齿",
        })

    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({"code": 1, "msg": f"推理失败: {str(e)}"}), 500

    finally:
        # 清理临时文件
        try:
            shutil.rmtree(tmp_dir, ignore_errors=True)
        except Exception:
            pass


@app.route("/segment-enhanced", methods=["POST"])
def segment_enhanced():
    """增强版分割：返回原始 mesh + 顶点标签（高质量可视化）。

    请求: multipart/form-data
        - file: .obj / .stl / .ply 文件
        - jaw_type: 'lower' 或 'upper'

    返回: JSON
        - code: 0=成功, 1=失败
        - verts: (N, 3) 顶点坐标
        - faces: (M, 3) 面片索引
        - vertex_labels: (N,) 顶点标签 (0=bg, 1..14=tooth)
        - teeth_info: [{name, fdi_id, vertex_count}, ...]
        - msg: 错误信息（失败时）
    """
    # 参数校验
    if "file" not in request.files:
        return jsonify({"code": 1, "msg": "未上传文件"}), 400

    file = request.files["file"]
    if not file.filename:
        return jsonify({"code": 1, "msg": "文件名为空"}), 400

    jaw_type = request.form.get("jaw_type", "lower")
    if jaw_type not in ("lower", "upper"):
        return jsonify({"code": 1, "msg": "jaw_type 必须是 lower 或 upper"}), 400

    # 当前仅支持下颌
    if jaw_type == "upper":
        return jsonify({"code": 1, "msg": "上颌模型暂未训练，目前仅支持下颌"}), 400

    # 保存上传文件到临时目录
    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in (".obj", ".stl", ".ply"):
        return jsonify({"code": 1, "msg": f"不支持的文件格式: {ext}"}), 400

    tmp_dir = tempfile.mkdtemp(prefix="teeth_upload_")
    tmp_path = os.path.join(tmp_dir, f"input{ext}")
    file.save(tmp_path)

    try:
        model, device = get_model()

        # 增强版推理
        result = predict_single_enhanced(
            file_path=tmp_path,
            jaw_type=jaw_type,
            model=model,
            device=device,
        )

        if not result['teeth_info']:
            return jsonify({
                "code": 1,
                "msg": "未检测到任何牙齿，请检查文件是否正确",
            })

        # 返回顶点坐标、面片、标签
        # 注意：顶点坐标需要转换为列表才能 JSON 序列化
        return jsonify({
            "code": 0,
            "verts": result['verts_orig'].tolist(),
            "faces": result['faces_orig'].tolist(),
            "vertex_labels": result['vertex_labels'].tolist(),
            "teeth_info": result['teeth_info'],
            "msg": f"增强分割完成，共 {len(result['teeth_info'])} 颗牙齿",
        })

    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({"code": 1, "msg": f"推理失败: {str(e)}"}), 500

    finally:
        # 清理临时文件
        try:
            shutil.rmtree(tmp_dir, ignore_errors=True)
        except Exception:
            pass


# ══════════════════════════════════════════════════════════
#  历史记录 API
# ══════════════════════════════════════════════════════════

@app.route("/api/samples")
def list_samples():
    """列出所有历史分割记录。

    返回: JSON
        - code: 0=成功
        - samples: [{name, tooth_count}, ...]
    """
    if not os.path.isdir(OUTPUT_DIR):
        return jsonify({"code": 0, "samples": []})

    samples = []
    for name in sorted(os.listdir(OUTPUT_DIR)):
        sample_dir = os.path.join(OUTPUT_DIR, name)
        if not os.path.isdir(sample_dir):
            continue
        # 统计 .stl 文件数
        stl_count = len([f for f in os.listdir(sample_dir) if f.endswith(".stl")])
        if stl_count > 0:
            samples.append({"name": name, "tooth_count": stl_count})

    return jsonify({"code": 0, "samples": samples})


@app.route("/api/teeth/<sample_name>")
def get_sample_teeth(sample_name):
    """获取某个样本的牙齿列表。

    参数:
        sample_name: 样本名称（目录名）

    返回: JSON
        - code: 0=成功
        - teeth: [{name, glb_url}, ...]
    """
    sample_dir = os.path.join(OUTPUT_DIR, sample_name)
    if not os.path.isdir(sample_dir):
        return jsonify({"code": 1, "msg": f"样本不存在: {sample_name}"}), 404

    teeth = []
    for fname in sorted(os.listdir(sample_dir)):
        if fname.endswith(".glb"):
            glb_url = f"/output/{sample_name}/{fname}"
            teeth.append({"name": fname.replace(".glb", ".stl"), "glb_url": glb_url})

    return jsonify({"code": 0, "teeth": teeth})


# ══════════════════════════════════════════════════════════
#  静态文件服务（输出目录）
# ══════════════════════════════════════════════════════════

@app.route("/output/<path:filepath>")
def serve_output(filepath):
    """提供输出目录下的 GLB/STL 文件下载。"""
    return send_from_directory(OUTPUT_DIR, filepath)


# ══════════════════════════════════════════════════════════
#  下载 API（保存到桌面）
# ══════════════════════════════════════════════════════════

def _get_desktop_path():
    """跨平台获取桌面路径。"""
    if platform.system() == "Windows":
        return os.path.join(os.path.expanduser("~"), "Desktop")
    elif platform.system() == "Darwin":
        return os.path.join(os.path.expanduser("~"), "Desktop")
    else:
        return os.path.join(os.path.expanduser("~"), "桌面")


@app.route("/api/download-to-desktop", methods=["POST"])
def download_to_desktop():
    """将单颗牙齿 STL 保存到桌面。

    请求: form-data
        - sample_name: 样本名
        - tooth_name: 牙齿文件名（如 tooth_31.stl）
    """
    sample_name = request.form.get("sample_name", "")
    tooth_name = request.form.get("tooth_name", "")

    if not sample_name or not tooth_name:
        return jsonify({"code": 1, "msg": "缺少参数"}), 400

    src_path = os.path.join(OUTPUT_DIR, sample_name, tooth_name)
    if not os.path.exists(src_path):
        return jsonify({"code": 1, "msg": f"文件不存在: {tooth_name}"}), 404

    desktop = _get_desktop_path()
    dest_dir = os.path.join(desktop, "牙齿分割结果", sample_name)
    os.makedirs(dest_dir, exist_ok=True)
    dest_path = os.path.join(dest_dir, tooth_name)

    shutil.copy2(src_path, dest_path)
    return jsonify({"code": 0, "msg": f"已保存到桌面: 牙齿分割结果/{sample_name}/{tooth_name}"})


@app.route("/api/download-all-to-desktop", methods=["POST"])
def download_all_to_desktop():
    """将某个样本的所有 STL 保存到桌面。

    请求: form-data
        - sample_name: 样本名
    """
    sample_name = request.form.get("sample_name", "")
    if not sample_name:
        return jsonify({"code": 1, "msg": "缺少 sample_name"}), 400

    sample_dir = os.path.join(OUTPUT_DIR, sample_name)
    if not os.path.isdir(sample_dir):
        return jsonify({"code": 1, "msg": f"样本不存在: {sample_name}"}), 404

    desktop = _get_desktop_path()
    dest_dir = os.path.join(desktop, "牙齿分割结果", sample_name)
    os.makedirs(dest_dir, exist_ok=True)

    count = 0
    for fname in os.listdir(sample_dir):
        if fname.endswith(".stl"):
            shutil.copy2(os.path.join(sample_dir, fname), os.path.join(dest_dir, fname))
            count += 1

    return jsonify({
        "code": 0,
        "msg": f"已保存 {count} 个文件到桌面: 牙齿分割结果/{sample_name}/",
    })


# ══════════════════════════════════════════════════════════
#  启动
# ══════════════════════════════════════════════════════════

def create_app():
    """工厂函数：创建并返回 Flask 应用。"""
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    return app


if __name__ == "__main__":
    print("=" * 50)
    print("[*] 牙齿分割服务器")
    print("=" * 50)
    print(f"项目根目录: {_PROJECT_ROOT}")
    print(f"输出目录  : {OUTPUT_DIR}")
    print(f"查看器地址: http://localhost:8000/viewer")
    print("=" * 50)

    # 预加载模型
    print("正在加载模型...")
    get_model()
    print("模型加载完成！\n")

    app.run(host="0.0.0.0", port=8000, debug=False)