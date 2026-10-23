"""上下颌接口回归测试（2026-10-17 上颌权重就位）。

覆盖三件事：
  1. 模型缓存按颌分开：get_model('lower'/'upper') 各加载一次、互不覆盖；
  2. 模型锚定切面对上下颌方向相反（下颌保留下方、上颌保留上方）；
  3. /segment 与 /segment-enhanced 不再拒绝 jaw_type='upper'。

运行: python tests/test_jaw_interface.py
"""
import os
import sys
import tempfile

import numpy as np

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_ROOT, "src"))

import server.app as server_app  # noqa: E402
from inference.predictor import output_sample_name  # noqa: E402


def _post_mesh(client, url, jaw_type):
    data = {"file": (tempfile.SpooledTemporaryFile(), "probe.obj"),
            "jaw_type": jaw_type}
    return client.post(url, data=data, content_type="multipart/form-data")


def test_get_model_caches_per_jaw():
    calls = []
    old_models, old_loader = server_app._models, server_app.load_model

    def fake_loader(jaw_type, device=None):
        calls.append(jaw_type)
        return (f"model-{jaw_type}", f"device-{jaw_type}")

    try:
        server_app._models = {}
        server_app.load_model = fake_loader
        lower1 = server_app.get_model("lower")
        upper1 = server_app.get_model("upper")
        lower2 = server_app.get_model("lower")
    finally:
        server_app._models = old_models
        server_app.load_model = old_loader

    assert calls == ["lower", "upper"], f"加载次数/顺序不对: {calls}"
    assert lower1 == ("model-lower", "device-lower")
    assert upper1 == ("model-upper", "device-upper")
    assert lower1 is lower2, "同一颌的模型应命中缓存"

    try:
        server_app.get_model("middle")
    except ValueError:
        pass
    else:
        raise AssertionError("非法 jaw_type 应抛 ValueError")


def test_anchor_cut_keep_direction():
    pred = np.zeros((128, 128, 128), dtype=np.int64)
    pred[10:20, 10:20, 20:30] = 1          # z 范围 20..29
    zs = np.array([-0.9, -0.5, 0.0, 0.5, 0.9])

    keep_low, z_low = server_app._anchor_cut_keep(zs, pred, "lower")
    assert keep_low is not None
    assert keep_low.tolist() == [False, True, True, True, True], keep_low
    assert abs(z_low - (-1.0 + 20.5 * server_app.PITCH
                        - server_app.CUT_MARGIN_PITCH)) < 1e-9

    keep_up, z_up = server_app._anchor_cut_keep(zs, pred, "upper")
    assert keep_up is not None
    assert keep_up.tolist() == [True, False, False, False, False], keep_up
    assert abs(z_up - (-1.0 + 29.5 * server_app.PITCH
                       + server_app.CUT_MARGIN_PITCH)) < 1e-9

    empty = np.zeros_like(pred)
    assert server_app._anchor_cut_keep(zs, empty, "lower") == (None, None)


def test_output_sample_name_avoids_jaw_collision():
    # 同患者的上下颌必须落到不同输出目录，下颌保持旧命名
    assert output_sample_name("01343APK_upper.obj", "upper") == "01343APK_upper"
    assert output_sample_name("01343APK_lower.obj", "lower") == "01343APK"
    assert output_sample_name("foo.obj", "upper") == "foo_upper"
    assert output_sample_name("foo.obj", "lower") == "foo"


def _fake_split_result(jaw_type):
    out_dir = os.path.join(server_app.OUTPUT_DIR, f"__jaw_probe_{jaw_type}__")
    return [{
        "name": "tooth_11.stl",
        "glb_path": os.path.join(out_dir, "tooth_11.glb"),
        "stl_path": os.path.join(out_dir, "tooth_11.stl"),
    }]


def test_segment_accepts_upper():
    seen = {}
    old_get, old_predict = server_app.get_model, server_app.predict_single

    def fake_get(jaw_type="lower"):
        seen["get_model"] = jaw_type
        return object(), "cpu"

    def fake_predict(**kwargs):
        seen["predict"] = kwargs.get("jaw_type")
        return _fake_split_result(kwargs.get("jaw_type", "lower"))

    try:
        server_app.get_model = fake_get
        server_app.predict_single = fake_predict
        client = server_app.create_app().test_client()
        resp = _post_mesh(client, "/segment", "upper")
        body = resp.get_json()
    finally:
        server_app.get_model, server_app.predict_single = old_get, old_predict

    assert resp.status_code == 200, (resp.status_code, body)
    assert body["code"] == 0, body
    assert seen == {"get_model": "upper", "predict": "upper"}, seen
    assert body["teeth"][0]["glb_url"].endswith("tooth_11.glb")


def test_segment_enhanced_accepts_upper():
    seen = {}
    old_get = server_app.get_model
    old_enh = server_app.predict_single_enhanced

    def fake_get(jaw_type="lower"):
        seen["get_model"] = jaw_type
        return object(), "cpu"

    def fake_enh(**kwargs):
        seen["enhanced"] = kwargs.get("jaw_type")
        return {
            "verts_orig": np.zeros((3, 3), dtype=np.float32),
            "faces_orig": np.array([[0, 1, 2]], dtype=np.int64),
            "vertex_labels": np.zeros(3, dtype=np.int64),
            "teeth_info": [{"name": "tooth_11.stl", "fdi_id": 11,
                            "vertex_count": 1}],
            "cut": {"applied": True},
        }

    try:
        server_app.get_model = fake_get
        server_app.predict_single_enhanced = fake_enh
        client = server_app.create_app().test_client()
        resp = _post_mesh(client, "/segment-enhanced", "upper")
        body = resp.get_json()
    finally:
        server_app.get_model, server_app.predict_single_enhanced = old_get, old_enh

    assert resp.status_code == 200, (resp.status_code, body)
    assert body["code"] == 0, body
    assert seen == {"get_model": "upper", "enhanced": "upper"}, seen


def main():
    tests = [
        test_get_model_caches_per_jaw,
        test_anchor_cut_keep_direction,
        test_output_sample_name_avoids_jaw_collision,
        test_segment_accepts_upper,
        test_segment_enhanced_accepts_upper,
    ]
    failed = 0
    for t in tests:
        try:
            t()
            print(f"  PASS  {t.__name__}")
        except AssertionError as e:
            failed += 1
            print(f"  FAIL  {t.__name__}: {e}")
        except Exception as e:  # noqa: BLE001
            failed += 1
            print(f"  ERROR {t.__name__}: {type(e).__name__}: {e}")
    print(f"\n{len(tests) - failed}/{len(tests)} passed")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
