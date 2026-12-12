# -*- coding: utf-8 -*-
"""牙齿分割与网格预览蓝图（``/segment``、``/segment-enhanced``、样本列表、
预处理/切割预览、输出静态文件）。

从 ``src/server/app.py`` 原样迁移；行为、请求字段、响应结构保持不变。
模型获取与推理入口通过 :func:`app_attr` 在调用时解析，保留既有
monkeypatch 契约（``tests/test_jaw_interface.py``）。
"""
from __future__ import annotations

import json
import os
import shutil
import tempfile
import uuid

import numpy as np
from flask import Blueprint, jsonify, request, send_from_directory

from config import settings
from inference.predictor import CrownInputError, MissingCrownAnchorError
from preprocess.curvature import build_model_input
from preprocess.mesh_loader import load_mesh_as_arrays
from preprocess.normalization import normalize_and_align
from preprocess.synth_crown_only import trim_crown_only
from preprocess.voxelizer import GRID_SIZE, MIN_BOUND, PITCH, voxelize
from utils.paths import OUTPUT_DIR, find_annotation

from ._bindings import app_attr

bp = Blueprint("segmentation", __name__)

NO_CUT_WARNING = settings.no_cut_warning
CUT_MARGIN_PITCH = settings.cut_margin_pitch


def _accept_mesh_upload():
    """公共文件校验。成功 → ((tmp_dir, tmp_path, jaw_type, base), None)；
    失败 → (None, (响应, 状态码))。"""
    if "file" not in request.files:
        return None, (jsonify({"code": 1, "msg": "未上传文件"}), 400)
    file = request.files["file"]
    if not file.filename:
        return None, (jsonify({"code": 1, "msg": "文件名为空"}), 400)
    jaw_type = request.form.get("jaw_type", settings.default_jaw)
    if jaw_type not in ("lower", "upper"):
        return None, (jsonify({"code": 1, "msg": "jaw_type 必须是 lower 或 upper"}), 400)
    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in (".obj", ".stl", ".ply"):
        return None, (jsonify({"code": 1, "msg": f"不支持的文件格式: {ext}"}), 400)
    tmp_dir = tempfile.mkdtemp(prefix="teeth_preview_")
    tmp_path = os.path.join(tmp_dir, f"input{ext}")
    file.save(tmp_path)
    base = os.path.splitext(os.path.basename(file.filename))[0]
    return (tmp_dir, tmp_path, jaw_type, base), None


def _write_obj(path, verts, faces):
    with open(path, "w", encoding="utf-8") as f:
        for v in verts:
            f.write(f"v {v[0]:.6f} {v[1]:.6f} {v[2]:.6f}\n")
        for t in faces:
            f.write(f"f {t[0] + 1} {t[1] + 1} {t[2] + 1}\n")


@bp.route("/segment", methods=["POST"])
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
    if "file" not in request.files:
        return jsonify({"code": 1, "msg": "未上传文件"}), 400

    file = request.files["file"]
    if not file.filename:
        return jsonify({"code": 1, "msg": "文件名为空"}), 400

    jaw_type = request.form.get("jaw_type", settings.default_jaw)
    if jaw_type not in ("lower", "upper"):
        return jsonify({"code": 1, "msg": "jaw_type 必须是 lower 或 upper"}), 400

    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in (".obj", ".stl", ".ply"):
        return jsonify({"code": 1, "msg": f"不支持的文件格式: {ext}"}), 400

    tmp_dir = tempfile.mkdtemp(prefix="teeth_upload_")
    tmp_path = os.path.join(tmp_dir, f"input{ext}")
    file.save(tmp_path)
    # 原始文件名必须留着：牙冠域切割的锚点靠它找同名标注 JSON
    upload_name = os.path.basename(file.filename)
    # 用户声明"此文件无牙龈"（牙模/已是牙冠域）→ 无标注时静默，不报警告
    assume_crown = request.form.get("assume_crown", "0") in ("1", "true", "True")

    try:
        model, device = app_attr("get_model")(jaw_type)

        cut_meta = {}
        results = app_attr("predict_single")(
            file_path=tmp_path,
            jaw_type=jaw_type,
            model=model,
            device=device,
            base_name=upload_name,
            on_missing_anchor="pass",
            meta_out=cut_meta,
        )
        if not cut_meta.get("applied") and not assume_crown:
            cut_meta["warning"] = NO_CUT_WARNING

        if not results:
            return jsonify({
                "code": 1,
                "msg": "未检测到任何牙齿，请检查文件是否正确",
            })

        sample_dir = os.path.dirname(results[0]["glb_path"])
        sample_name = os.path.basename(sample_dir)

        teeth = []
        for r in results:
            glb_rel = os.path.relpath(r["glb_path"], OUTPUT_DIR)
            glb_url = "/output/" + glb_rel.replace("\\", "/")
            teeth.append({"name": r["name"], "glb_url": glb_url})

        msg = f"分割完成，共 {len(teeth)} 颗牙齿"
        if cut_meta.get("warning"):
            msg += " · ⚠ " + cut_meta["warning"]
        return jsonify({
            "code": 0,
            "teeth": teeth,
            "sample_name": sample_name,
            "cut": cut_meta,
            "msg": msg,
        })

    except MissingCrownAnchorError as e:
        # 缺同名标注：模型只在切割域上训练过，明确失败而不是静默产出垃圾
        return jsonify({"code": 1, "reason": "no_annotation", "msg": str(e)}), 400

    except CrownInputError as e:
        # 切割异常（标注长度不匹配 / 保留比例越界）
        return jsonify({"code": 1, "reason": "cut_failed", "msg": str(e)}), 422

    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({"code": 1, "msg": f"推理失败: {str(e)}"}), 500

    finally:
        try:
            shutil.rmtree(tmp_dir, ignore_errors=True)
        except Exception:
            pass


@bp.route("/segment-enhanced", methods=["POST"])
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
    if "file" not in request.files:
        return jsonify({"code": 1, "msg": "未上传文件"}), 400

    file = request.files["file"]
    if not file.filename:
        return jsonify({"code": 1, "msg": "文件名为空"}), 400

    jaw_type = request.form.get("jaw_type", settings.default_jaw)
    if jaw_type not in ("lower", "upper"):
        return jsonify({"code": 1, "msg": "jaw_type 必须是 lower 或 upper"}), 400

    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in (".obj", ".stl", ".ply"):
        return jsonify({"code": 1, "msg": f"不支持的文件格式: {ext}"}), 400

    tmp_dir = tempfile.mkdtemp(prefix="teeth_upload_")
    tmp_path = os.path.join(tmp_dir, f"input{ext}")
    file.save(tmp_path)
    upload_name = os.path.basename(file.filename)
    assume_crown = request.form.get("assume_crown", "0") in ("1", "true", "True")

    try:
        model, device = app_attr("get_model")(jaw_type)

        result = app_attr("predict_single_enhanced")(
            file_path=tmp_path,
            jaw_type=jaw_type,
            model=model,
            device=device,
            base_name=upload_name,
            on_missing_anchor="pass",
        )
        cut_meta = dict(result.get('cut') or {})
        if not cut_meta.get("applied") and not assume_crown:
            cut_meta["warning"] = NO_CUT_WARNING

        if not result['teeth_info']:
            return jsonify({
                "code": 1,
                "msg": "未检测到任何牙齿，请检查文件是否正确",
            })

        return jsonify({
            "code": 0,
            "verts": result['verts_orig'].tolist(),
            "faces": result['faces_orig'].tolist(),
            "vertex_labels": result['vertex_labels'].tolist(),
            "teeth_info": result['teeth_info'],
            "cut": cut_meta,
            "msg": f"增强分割完成，共 {len(result['teeth_info'])} 颗牙齿",
        })

    except MissingCrownAnchorError as e:
        return jsonify({"code": 1, "reason": "no_annotation", "msg": str(e)}), 400

    except CrownInputError as e:
        return jsonify({"code": 1, "reason": "cut_failed", "msg": str(e)}), 422

    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({"code": 1, "msg": f"推理失败: {str(e)}"}), 500

    finally:
        try:
            shutil.rmtree(tmp_dir, ignore_errors=True)
        except Exception:
            pass


@bp.route("/api/samples")
def list_samples():
    """列出所有历史分割记录（output/ 下含 .stl 的目录）。"""
    if not os.path.isdir(OUTPUT_DIR):
        return jsonify({"code": 0, "samples": []})

    samples = []
    for name in sorted(os.listdir(OUTPUT_DIR)):
        sample_dir = os.path.join(OUTPUT_DIR, name)
        if not os.path.isdir(sample_dir):
            continue
        stl_count = len([f for f in os.listdir(sample_dir) if f.endswith(".stl")])
        if stl_count > 0:
            samples.append({"name": name, "tooth_count": stl_count})

    return jsonify({"code": 0, "samples": samples})


@bp.route("/api/teeth/<sample_name>")
def get_sample_teeth(sample_name):
    """获取某个样本的牙齿列表（.glb → /output/...）。"""
    sample_dir = os.path.join(OUTPUT_DIR, sample_name)
    if not os.path.isdir(sample_dir):
        return jsonify({"code": 1, "msg": f"样本不存在: {sample_name}"}), 404

    teeth = []
    for fname in sorted(os.listdir(sample_dir)):
        if fname.endswith(".glb"):
            glb_url = f"/output/{sample_name}/{fname}"
            teeth.append({"name": fname.replace(".glb", ".stl"), "glb_url": glb_url})

    return jsonify({"code": 0, "teeth": teeth})


@bp.route("/preprocess-view", methods=["POST"])
def preprocess_view():
    """预处理可视化：返回 归一化网格 + 128³ 体素占用（模型真实输入）。

    与 batch_preprocess 同口径：默认先做牙冠域切割（12.stl 式）——
      ① 服务器存在同名标注 JSON → 标注锚定切割（与切割管线同款，原始空间）
      ② 否则（临床文件）→ 对应颌的模型预测锚定（归一化空间切割）
    传表单 cut=0 可查看未切割的原始预处理结果。
    """
    task, err = _accept_mesh_upload()
    if err is not None:
        return err
    tmp_dir, tmp_path, jaw_type, base = task
    do_cut = request.form.get("cut", "1") not in ("0", "false", "False")
    try:
        verts, faces = load_mesh_as_arrays(tmp_path)
        cut_note = "未切割"
        normed_verts = None  # 模型锚定路径已在归一化空间完成切割

        if do_cut:
            jp = find_annotation(base, jaw_type)
            if jp is not None:
                with open(jp, "r", encoding="utf-8") as f:
                    lab = np.asarray(json.load(f)["labels"], dtype=np.int64)
                try:
                    verts, faces, _lab, _used, tinfo = trim_crown_only(verts, faces, lab)
                    cut_note = (f"牙冠域切割·标注锚定"
                                f"（{os.path.basename(jp)}，保留 {tinfo['frac']:.0%}）")
                except ValueError as ex:
                    cut_note = f"未切割（标注锚定失败: {ex}）"
            else:
                # 无同名标注：先用对应颌的模型跑未切割体素，按牙齿锚点定切面
                voxel_uncut, _vo, faces_uncut, _npx, verts_uncut = \
                    app_attr("preprocess_mesh")(tmp_path, jaw_type)
                model, device = app_attr("get_model")(jaw_type)
                model_in = build_model_input(voxel_uncut, verts_uncut, faces_uncut)
                pred, _probs = app_attr("run_inference")(model, model_in, device)
                vn_u = np.asarray(verts_uncut, dtype=np.float64)
                keep_v, z_cut = app_attr("_anchor_cut_keep")(vn_u[:, 2], pred, jaw_type)
                if keep_v is not None:
                    keep_f = keep_v[faces_uncut].all(axis=1)
                    if keep_v.mean() > 0.05 and int(keep_f.sum()) > 0:
                        used = np.unique(faces_uncut[keep_f])
                        remap = np.full(len(vn_u), -1, dtype=np.int64)
                        remap[used] = np.arange(len(used))
                        normed_verts = vn_u[used]
                        faces = remap[faces_uncut[keep_f]]
                        cut_note = (f"牙冠域切割·模型锚定（保留 {keep_v.mean():.0%}）"
                                    f" · 警告：模型锚点实测偏 3.5~15mm，仅供参考")
                    else:
                        cut_note = "未切割（模型锚定异常）"
                else:
                    cut_note = "未切割（模型未检出牙齿）"

        if normed_verts is None:
            vn, fn = normalize_and_align(verts, faces, jaw=jaw_type)
            vn = np.asarray(vn, dtype=np.float64)
        else:
            vn, fn = normed_verts, faces
        fn = np.asarray(fn, dtype=np.int64)

        voxel = voxelize(vn, fn, grid_size=GRID_SIZE)
        # 焊接（STL 面汤 → 共享顶点）供前端高效渲染
        _vw, fw, (vnw,), _inv = app_attr("weld_mesh_vertices")(
            vn, fn, extras=(vn,))
        vnw = np.asarray(vnw, dtype=np.float64)
        idx = np.argwhere(voxel > 0)
        lin = (idx[:, 0].astype(np.int64) * GRID_SIZE + idx[:, 1]) * GRID_SIZE + idx[:, 2]
        fg_ratio = float((voxel > 0).mean())
        return jsonify({
            "code": 0,
            "verts": np.round(vnw, 4).tolist(),
            "faces": np.asarray(fw).tolist(),
            "voxel_lin": lin.tolist(),
            "pitch": float(PITCH),
            "min_bound": float(MIN_BOUND[0]),
            "fg_ratio": fg_ratio,
            "n_voxels": int(lin.size),
            "cut": bool(do_cut),
            "msg": (f"{cut_note} · 归一化网格 {len(vnw):,} 顶点，"
                    f"体素 {int(lin.size):,}，前景占比 {fg_ratio:.2%}"),
        })
    except Exception as e:  # noqa: BLE001
        import traceback
        traceback.print_exc()
        return jsonify({"code": 1, "msg": f"预处理失败: {str(e)}"}), 500
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


@bp.route("/cut-preview", methods=["POST"])
def cut_preview():
    """牙模化切割预览：切掉牙龈 → 12.stl 式牙冠域（返回切割后网格 + 下载链接）。"""
    task, err = _accept_mesh_upload()
    if err is not None:
        return err
    tmp_dir, tmp_path, jaw_type, base = task
    try:
        voxel, verts_orig, faces_orig, _np, verts_norm = \
            app_attr("preprocess_mesh")(tmp_path, jaw_type)
        # 双通道输入须在焊接前拼（凹度逐顶点算，顶点集不能变）
        model_in = build_model_input(voxel, verts_norm, faces_orig)
        vw, fw, (vnw,), inv = app_attr("weld_mesh_vertices")(
            verts_orig, faces_orig, extras=(verts_norm,))
        vnw = np.asarray(vnw, dtype=np.float64)
        fw = np.asarray(fw, dtype=np.int64)

        jp = find_annotation(base, jaw_type)
        if jp is not None:
            with open(jp, "r", encoding="utf-8") as f:
                lab = np.asarray(json.load(f)["labels"], dtype=np.int64)
            lab_w = np.zeros(len(vw), dtype=np.int64)
            lab_w[inv] = lab
            tooth = lab_w > 0
            if int(tooth.sum()) < 100:
                return jsonify({"code": 1, "msg": "同名标注里牙齿顶点过少"}), 400
            if jaw_type == "lower":
                z_cut = float(np.percentile(vnw[tooth, 2], 0.5)) - CUT_MARGIN_PITCH
                keep_v = vnw[:, 2] >= z_cut
            else:
                z_cut = float(np.percentile(vnw[tooth, 2], 99.5)) + CUT_MARGIN_PITCH
                keep_v = vnw[:, 2] <= z_cut
            anchor = f"标注锚定（{os.path.basename(jp)}）"
        else:
            model, device = app_attr("get_model")(jaw_type)
            pred, _probs = app_attr("run_inference")(model, model_in, device)
            keep_v, z_cut = app_attr("_anchor_cut_keep")(vnw[:, 2], pred, jaw_type)
            if keep_v is None:
                return jsonify({"code": 1, "msg": "模型未检出牙齿，无法锚定切割"}), 400
            # 2026-10-06 实测：未切割输入上模型预测不可靠，该锚点偏 3.5~15mm
            anchor = "模型预测锚定（警告：锚点实测偏 3.5~15mm，仅供参考）"

        keep_f = keep_v[fw].all(axis=1)
        if keep_v.mean() < 0.05 or int(keep_f.sum()) == 0:
            return jsonify({"code": 1, "msg": "切割后几何为空（锚定异常）"}), 500

        used = np.unique(fw[keep_f])
        remap = np.full(len(vw), -1, dtype=np.int64)
        remap[used] = np.arange(len(used))
        out_v = vnw[used]
        out_f = remap[fw[keep_f]]

        out_name = base + "_cut_preview.obj"
        out_dir = os.path.join(OUTPUT_DIR, "cut_preview")
        os.makedirs(out_dir, exist_ok=True)
        _write_obj(os.path.join(out_dir, out_name), out_v, out_f)

        return jsonify({
            "code": 0,
            "verts": np.round(out_v, 4).tolist(),
            "faces": out_f.tolist(),
            "kept_frac": float(keep_v.mean()),
            "z_cut": z_cut,
            "anchor": anchor,
            "download_url": f"/output/cut_preview/{out_name}",
            "msg": f"{anchor}，保留顶点 {keep_v.mean():.0%}（预览为归一化空间）",
        })
    except Exception as e:  # noqa: BLE001
        import traceback
        traceback.print_exc()
        return jsonify({"code": 1, "msg": f"切割失败: {str(e)}"}), 500
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


@bp.route("/output/<path:filepath>")
def serve_output(filepath):
    """提供输出目录下的 GLB/STL 文件下载。"""
    return send_from_directory(OUTPUT_DIR, filepath)
