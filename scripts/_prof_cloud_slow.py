"""一次性性能剖析：完整增强链路（UI 用的那条）在 12.stl 上各阶段耗时。

运行: .venv/Scripts/python.exe scripts/_prof_cloud_slow.py
"""
import cProfile
import os
import pstats
import sys
import time

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_ROOT, "src"))

from inference.predictor import load_model, predict_single_enhanced  # noqa: E402

STL = r"C:\Users\岁安\Desktop\STL结果\12.stl"


def main():
    model, device = load_model("lower")
    t0 = time.time()
    prof = cProfile.Profile()
    prof.enable()
    res = predict_single_enhanced(
        STL, "lower", model=model, device=device, base_name="12.stl",
        output_dir=os.path.join(_ROOT, "output", "_prof"),
        on_missing_anchor="pass")
    prof.disable()
    print(f"\n总耗时 {time.time() - t0:.1f}s  牙齿数={len(res['teeth_info'])}")

    st = pstats.Stats(prof)
    st.sort_stats("cumulative").print_stats(28)


if __name__ == "__main__":
    main()
