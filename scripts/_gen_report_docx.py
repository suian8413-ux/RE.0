# -*- coding: utf-8 -*-
"""生成组会报告 Word 文档（2026-10-01 ~ 2026-10-07 修改日志整合）。

一次性脚本：数据来源为 memory 修改日志 + git 提交记录，数字均为项目实测口径。
用法: python scripts/_gen_report_docx.py
"""
from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn

CN_FONT = "Microsoft YaHei"
EN_FONT = "Times New Roman"


def set_font(run, size=10.5, bold=False, color=None, cn=CN_FONT, en=EN_FONT):
    run.font.name = en
    run.font.size = Pt(size)
    run.font.bold = bold
    if color:
        run.font.color.rgb = RGBColor(*color)
    r = run._element.rPr.rFonts
    r.set(qn("w:eastAsia"), cn)


def para(doc, text, size=10.5, bold=False, align=None, space_after=6,
         first_line_indent=None, color=None, cn=CN_FONT):
    p = doc.add_paragraph()
    if align is not None:
        p.alignment = align
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = 1.4
    if first_line_indent is not None:
        p.paragraph_format.first_line_indent = Pt(first_line_indent)
    run = p.add_run(text)
    set_font(run, size=size, bold=bold, color=color, cn=cn)
    return p


def bullet(doc, text, size=10.5, bold_prefix=None, level=0):
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(3)
    p.paragraph_format.line_spacing = 1.35
    p.paragraph_format.left_indent = Cm(0.74 + 0.6 * level)
    p.paragraph_format.first_line_indent = Cm(-0.5)
    run0 = p.add_run("• " if level == 0 else "– ")
    set_font(run0, size=size)
    if bold_prefix:
        rb = p.add_run(bold_prefix)
        set_font(rb, size=size, bold=True)
    run = p.add_run(text)
    set_font(run, size=size)
    return p


def heading(doc, text, level=1):
    sizes = {1: 15, 2: 12.5, 3: 11}
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(14 if level == 1 else 10)
    p.paragraph_format.space_after = Pt(6)
    run = p.add_run(text)
    set_font(run, size=sizes.get(level, 11), bold=True,
             color=(0x1F, 0x3B, 0x63) if level <= 2 else None)
    return p


def make_table(doc, headers, rows, widths=None, font_size=9.5):
    t = doc.add_table(rows=1 + len(rows), cols=len(headers))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for j, h in enumerate(headers):
        cell = t.rows[0].cells[j]
        cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = cell.paragraphs[0].add_run(h)
        set_font(run, size=font_size, bold=True)
        shd = cell._tc.get_or_add_tcPr()
        from docx.oxml import OxmlElement
        el = OxmlElement("w:shd")
        el.set(qn("w:fill"), "D9E2F3")
        shd.append(el)
    for i, row in enumerate(rows):
        for j, val in enumerate(row):
            cell = t.rows[i + 1].cells[j]
            run = cell.paragraphs[0].add_run(str(val))
            set_font(run, size=font_size)
            cell.paragraphs[0].paragraph_format.space_after = Pt(2)
            cell.paragraphs[0].paragraph_format.line_spacing = 1.2
    if widths:
        for j, w in enumerate(widths):
            for row in t.rows:
                row.cells[j].width = Cm(w)
    return t


def main():
    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)
    sec.left_margin = sec.right_margin = Cm(2.4)
    sec.top_margin = sec.bottom_margin = Cm(2.4)

    # ---------- 封面标题 ----------
    para(doc, "CBCT 牙齿三维分割系统（RE.0）", size=18, bold=True,
         align=WD_ALIGN_PARAGRAPH.CENTER, space_after=4)
    para(doc, "阶段工作报告", size=18, bold=True,
         align=WD_ALIGN_PARAGRAPH.CENTER, space_after=10)
    para(doc, "—— 2026 年 10 月 1 日至 10 月 7 日修改内容与实现效果 ——", size=12,
         align=WD_ALIGN_PARAGRAPH.CENTER, space_after=16, color=(0x55, 0x55, 0x55))
    para(doc, "汇报人：_______________          汇报日期：2026 年 10 月 16 日",
         size=11, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=4)
    para(doc, "报告性质：组会工作汇报（工程进展 + 实验效果）", size=10.5,
         align=WD_ALIGN_PARAGRAPH.CENTER, space_after=4,
         color=(0x55, 0x55, 0x55))
    para(doc, "数据口径说明：本文全部量化数字均来自本项目实测（诊断 / 标定脚本输出），"
              "样本编号与口径随数字标注；推断与建议均已单独标明。",
         size=9.5, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=18,
         color=(0x55, 0x55, 0x55))

    # ---------- 一、工作概述 ----------
    heading(doc, "一、工作概述", 1)
    para(doc,
         "本期工作围绕「分割结果可视化质量」的核心问题（漏涂、误涂、牙间交界错图、边界碎）"
         "开展系统性归因与修复，横跨训练标签构造、输入体素化、模型输入通道、概率传播、"
         "后处理管线、训练–推理域对齐六个层面。期间完成 15 次功能性代码提交（累计新增约 4,800 行）、"
         "10 个诊断 / 标定脚本、43 项回归测试全绿，并发现并修复了自项目第一天起就存在的"
         "输入体素化重大历史 bug。",
         first_line_indent=21)
    para(doc,
         "以主测试样本 0EJBIPTC（下颌，含 GT 顶点标注）为例，端到端牙齿顶点准确率由 "
         "65.5%（期初旧后处理口径）提升至 98.96%，漏涂率 31.07%→0.0%，误涂率 52.3%→20.8%；"
         "新模型牙冠域切割 Dice 0.18→0.87；用户上传牙模（12.stl）从「只切出零星碎片」修复到"
         "「13 颗完整牙」。以下按时间线分四个阶段汇报修改内容与实测效果。",
         first_line_indent=21)

    # ---------- 二、阶段明细 ----------
    heading(doc, "二、阶段工作明细（按时间线）", 1)

    # --- 阶段 1 ---
    heading(doc, "阶段 1（10.01）：三层改进标定收尾 + 薄标签重训方案定稿", 2)

    heading(doc, "1. 三层改进（距离加权传播 / 边界回缩 / 连通域过滤）标定并上线", 3)
    bullet(doc, "对 25 组配置做标定扫描（scripts/calibrate_erosion.py，样本 0EJBIPTC），"
                "并把标定脚本的硬映射改为直接调用线上 propagate_label_to_mesh 保证同源。",
           bold_prefix="修改内容：")
    bullet(doc, "胜出配置 hard-round r=1.5 上线为默认：牙齿顶点准确率 91.15%、漏涂 1.36%、"
                "错类 7.50%、误涂 33.61%——误涂较基线 52.32% 降低约 19 个百分点，"
                "仅付出 1.3pp 牙齿准确率代价。r≥2.0 起漏涂陡增（10.35%），"
                "r=2.5 触发单类回滚保护。",
           bold_prefix="实现效果：")
    bullet(doc, "软（置信度加权）传播实测为负收益：误涂 ~51%（对比硬传播 33.6%），"
                "原因是 KNN 把标签晕染区的高置信错误预测外推约 1.5 体素；保留为可选项，待重训后复评。",
           bold_prefix="机制结论：")

    heading(doc, "2. 端区薄保护回缩（治牙根漏涂）", 3)
    bullet(doc, "shrink_foreground 新增 protect_thin 参数（thin_free=2.5、end_zone=0.65）："
                "牙根位于类主轴端区，端区内限制回缩深度、侧面照常全额回缩——"
                "与「牙龈晕染边」按厚度区分不开、按方向可分开。",
           bold_prefix="修改内容：")
    bullet(doc, "联合调参（0EJBIPTC 真值误涂 / 12.stl 根部漏涂）：关闭时 33.5% / 32.8%，"
                "默认参数下 46.7% / 13.5%。根部漏涂从约 1/3 降到约 1/8；"
                "代价是端区误涂回升（保住牙根时周围晕染一并保住，属保根固有代价）。",
           bold_prefix="实现效果：")

    heading(doc, "3. STL 三角面汤 bug（上传 .stl 报「未检测到任何牙齿」）", 3)
    bullet(doc, "STL 顶点不共享（12.stl 达 102 万顶点），连通域过滤把整网格当碎块清零。"
                "修复：推理入口按坐标焊接顶点（weld_mesh_vertices，102 万→17 万顶点）。",
           bold_prefix="修改内容 / 效果：")
    bullet(doc, "12.stl 从接口报错恢复为正常分割；.obj 网格无此问题，故此前未暴露。",
           bold_prefix="实现效果：")

    heading(doc, "4. 第四层「薄标签重训」方案定稿（五阶段 A–E）", 3)
    bullet(doc, "标签壳厚 max_dist 2.5→1.2 PITCH（壳外溢 = 牙龈误涂的教材级成因）；"
                "修复翻转增广缺类别重映射（x 轴翻转后 FDI 1↔8…7↔14，FLIP_REMAP 表）；"
                "修复 trainer 传裸患者 ID 导致匹配 0 样本的后缀 bug；"
                "训练前归档旧权重防止断点续训串权重。此方案为后续 10.03 重训的执行清单。",
           bold_prefix="修改内容：")

    # --- 阶段 2 ---
    heading(doc, "阶段 2（10.02–10.03）：三大根因改造（标签 / 体素化 / 传播）", 2)

    heading(doc, "5. 标签改造 v3：接触壁最近顶点归属（rule=nearest）", 3)
    bullet(doc, "label_parser 新增 voxelize_by_nearest_vertex：体素归属取全局最近牙顶点的类别，"
                "与 FDI 遍历顺序无关（旧规则 firstwin 按字典序先到先得，在接触壁上系统性偏袒小编号牙）；"
                "并列取小类、壳厚截断语义不变；单测 6 项（顺序无关、缝落几何中面等）。",
           bold_prefix="修改内容：")
    bullet(doc, "10 例静态度量 A/B：前景差异仅 2.85% 且全部是相邻牙接触带互换（截断严格保持）；"
                "37 号 +2.5%、47 号 +2.6% 找回归属体素，31 号 −10.6%（让出字典序红利）。"
                "缝偏移估计 ≤0.08 PITCH（≪1 体素），证实朴素最近顶点可用。"
                "600 例下颌全量标签重建启动。",
           bold_prefix="实现效果：")

    heading(doc, "6. 【重大历史 bug】输入体素化 2× 塌缩：round 银行家舍入 → floor", 3)
    bullet(doc, "voxelizer 重映射 np.round((world−MIN)/PITCH − 0.5) 中偏移恰为半整数，"
                "numpy 银行家舍入把相邻索引并入同一格 → 三轴各 2× 塌缩（斑马格、奇数切片全空）。"
                "证据：合成 32³ 立方体（29,791 体素）塌成 16³（4,096）；存量训练 npy 100% 只占偶数索引。"
                "修复：改 np.floor，与体素中心约定一致；加回归测试（红→绿）。",
           bold_prefix="修改内容：")
    bullet(doc, "全项目输入的有效分辨率从 ≈64³（等效 pitch 1.75mm）恢复为设计值 128³（0.44mm），"
                "且零显存开销——这是最便宜的一次「分辨率翻倍」。此前门牙错涂、薄结构漏涂、"
                "「分辨率不够」的体感均与此直接相关。",
           bold_prefix="实现效果：")
    bullet(doc, "旧模型只认斑马格输入（喂全分辨率输入准确率 97.8%→39.7%），"
                "故修复后必须重建体素 + 重训，旧模型即告作废；此结论也重新定基了所有"
                "「分辨率受限」的历史判断。",
           bold_prefix="配套影响：")

    heading(doc, "7. 薄标签模型训练 + D 阶段后处理重标定", 3)
    bullet(doc, "按第四层方案训练薄标签模型（128³，lower_unet_best.pth，10.03 产出），"
                "并对标定集（0EJBIPTC + 缺牙例 01M0RWA6）重扫后处理参数。",
           bold_prefix="修改内容：")
    bullet(doc, "胜出配置 hard + floor 索引映射 + r=0 并落线上默认：floor 牙齿准确率 97.88/95.46 "
                "vs round 93.97/92.10（round 的历史优势是补偿旧模型半体素场偏移，新模型场无偏）；"
                "31 号低召回问题在 floor 下消失。验收对照（0EJBIPTC）：错类 2.06% ✓（<5%）、"
                "漏涂 0.06% ✓（<2%）、误涂 32.83% ✗（目标 <15%）。",
           bold_prefix="实现效果：")
    bullet(doc, "三条机制性结论：① shrink_foreground 的回缩量 r∈(0,1) 全是无操作"
                "（EDT 边界层深度从 1.0 起步），只有 r=0 / r=1.0 两档，「从 0.5 起扫」做不到；"
                "② 缺牙旁幻影斑块是高置信幻觉（conf=0.9 下仍 3,222 顶点），fill/smooth/置信门控全部无效，"
                "须训练侧治本；③ 牙龈误涂残余 ~33% 是标签壳对称跨牙面所致，后处理碰不到。"
                "同时修复 compute_dice 口径（真值缺类不再记 0 分硬零）。",
           bold_prefix="机制结论：")

    heading(doc, "8. 传播升级：三线性概率传播（治前牙交界错图 + 边界碎）", 3)
    bullet(doc, "新增 propagate_probs_trilinear：概率场高斯平滑后按顶点坐标三线性采样 argmax，"
                "取代单体素查表（把牙间缝钉死在 0.87mm 体素墙上、放大逐体素抖动）；"
                "已落线上默认（blur_sigma=0.7）。",
           bold_prefix="修改内容：")
    bullet(doc, "三例标定（hard-floor → 三线性+blur0.7）：错类 1.88/2.96/2.25%→1.07/2.53/1.70%；"
                "误涂 31.9/28.8/36.2%→27.4/23.7/30.4%；边界小岛 6/14/4→0/1/0（基本清零）。"
                "端到端（0EJBIPTC）准确率 98.88%、漏涂 0.02%。"
                "blur=1.2 为「误涂优先档」：误涂 10.8~13.7%，首次打穿 <15% 验收线，"
                "代价漏涂升至 0.6~2.7%。",
           bold_prefix="实现效果：")
    bullet(doc, "「边界碎」与「交界错图」是同一机制的两个表现（缝位置抖动）；"
                "平滑会压低 1 体素薄结构的峰值使其被背景盖过——误涂不升反降，"
                "这是 soft-KNN 做不到的。",
           bold_prefix="机制结论：")

    heading(doc, "9. 凹槽吸附切缝（牙↔牙 + 牙↔牙龈边界）", 3)
    bullet(doc, "refine_seams_by_crease：把相邻预测类交界吸附到网格自身几何凹槽（分水岭重切）；"
                "扩展到含牙龈的 (0, 牙) 边界，同一机制把牙–龈边界拉回牙龈沟。"
                "含符号自校准（归一化镜像翻转未同步翻面片绕向，凹度可能全局反号）。",
           bold_prefix="修改内容：")
    bullet(doc, "端到端 A/B（0EJBIPTC / 缺牙例 01M0RWA6）：误涂 26.30→20.78% / 22.70→17.57%"
                "（各 −5pp）；准确率 98.88→98.96 / 97.14→97.61%；缺牙例前牙抢占大幅下降"
                "（32 号 326→233、42 号 331→250，降 20–30%）。单测 12 项（合成余弦谷："
                "缝从偏 0.15 拉回 |x|<0.08）。",
           bold_prefix="实现效果：")

    # --- 阶段 3 ---
    heading(doc, "阶段 3（10.05–10.06）：训练–推理域对齐 + 后处理管线修复", 2)

    heading(doc, "10. 牙冠域切割集成进预处理管线 + UI 预览", 3)
    bullet(doc, "trim_crown_only 切割默认进预处理；UI 新增「查看预处理」「切割预览」按钮；"
                "新增跨域差异诊断脚本（全维度对比报告）。",
           bold_prefix="修改内容 / 效果：")

    heading(doc, "11. 训练–推理域不匹配修复（新权重 dice 0.18 的根因）", 3)
    bullet(doc, "训练侧是「先切牙冠域 → 归一化对齐 → 体素化」，推理侧不切割——切割在归一化之前，"
                "会连带改变 PCA 主轴与缩放系数，实为两个坐标系。修复：新增 prepare_crown_input "
                "与训练路径逐元素一致（含回归断言），两条推理链路改走它。",
           bold_prefix="修改内容：")
    bullet(doc, "逐类 Dice（3 例验证）：未切割输入 0.183/0.267/0.259 → 切割输入 0.786/0.796/0.785"
                "（旧权重）；用户云端新权重进一步达 0.869/0.871，且 class 4 幻影消失"
                "（FDI 34 的 Dice 0.002→0.859）。",
           bold_prefix="实现效果：")

    heading(doc, "12. 后处理顺序 bug（「完美漏掉一颗牙」）", 3)
    bullet(doc, "clean_prediction 每类 keep_largest 时，贴牙面的小连通域先被「空域幻影大块」挤掉，"
                "随后距离过滤再清掉幻影 → 整类归零、牙消失。修复：距离过滤提前到 keep_largest 之前"
                "（Step 2a），并含「无距离先验则复现原行为」的因果对照测试。",
           bold_prefix="修改内容：")
    bullet(doc, "01343APK 上 FDI 34 顶点数 58→4,808；牙齿顶点准确率 92.1%→98.4%，漏涂 6.3%→0.0%。",
           bold_prefix="实现效果：")

    heading(doc, "13. 无标注放行策略 + 误涂重标定 + 诊断脚本", 3)
    bullet(doc, "临床/牙模文件常无标注锚点：从「缺标注即报错」改为「默认放行 + 显眼警告」"
                "（表单勾选「此文件无牙龈」静默警告）；12.stl 牙模实测切出 13 颗牙（31-36/41-47，缺 37）。"
                "误涂重标定上线 blur=1.2（两例 52.4/38.0%→36.7/27.6%），erode 路线出局。"
                "新增四个诊断脚本：口径对照 / 幻影定位 / 后处理标定 / 锯齿归因。",
           bold_prefix="修改内容 / 效果：")
    bullet(doc, "无标注锚点的三条候选路线（模型锚定 / 常数切面 / 混合）实测全部不达标"
                "（偏差 3.5~15mm / 仅 41.7% 落入容差），已系统性排除，暂不实施。",
           bold_prefix="否定结论：")

    # --- 阶段 4 ---
    heading(doc, "阶段 4（10.07）：凹度通道——双通道模型输入", 2)

    heading(doc, "14. 新增凹度通道（占据 + 凹度）治牙缝锯齿", 3)
    bullet(doc, "牙缝是几十微米深的表面凹槽，二值化体素输入后信息完全消失 → 模型只能靠位置先验"
                "盲猜缝位（交界毛刺是 GT 的 1.9~2.1 倍，后处理上限只能削 8%）。"
                "新增 src/preprocess/curvature.py：顶点凹度 → 体素 max 聚合 → (2,G,G,G) 双通道输入；"
                "训练/推理/增广全链同步。",
           bold_prefix="修改内容：")
    bullet(doc, "可分性实测：非缝体素 P85 阈值下缝体素命中 91.2%/92.0%、误报仅 15.0%；"
                "双通道重训模型（云端）对凹度通道高度依赖——通道置零后牙齿体素 9,956→5，"
                "证实模型确实在用该信息。",
           bold_prefix="实现效果：")

    heading(doc, "15. 三角汤网格致凹度通道恒零（上传 STL 只切出碎片）", 3)
    bullet(doc, "STL 每面自带 3 个独立顶点，一环邻域只有自身三角形 → 凹度恒为 0 → 模型塌陷、"
                "输出零星碎片。修复：curvature 内部先按坐标焊接再算一环并映回原顶点；"
                "已焊接网格走原路径逐位不变（训练端零影响、无需重训）。",
           bold_prefix="修改内容：")
    bullet(doc, "12.stl 修复前输出 7 个碎片（2.7~94KB），修复后 13 颗完整牙"
                "（每颗 5.2k~15.5k 顶点）。诊断脚本同步双通道输入。",
           bold_prefix="实现效果：")

    # ---------- 三、量化汇总 ----------
    heading(doc, "三、量化效果汇总", 1)
    para(doc, "下表为期初（9 月末诊断基线 / 旧管线）与期末（10.07 线上默认）对照。"
              "标注样本者为该样本口径；未标注的为三例标定集均值或代表值。",
         size=9.5, color=(0x55, 0x55, 0x55))
    make_table(
        doc,
        ["指标（口径）", "期初", "期末", "主要贡献项"],
        [
            ["牙齿顶点准确率（0EJBIPTC 端到端）", "65.5%", "98.96%", "后处理修复 + 标定 + 传播/切缝"],
            ["漏涂率（0EJBIPTC）", "31.07%", "0.0%", "restrict_to_voxel 修复 + 端区保护"],
            ["误涂率（0EJBIPTC 真值）", "52.32%", "20.78%", "r 回缩标定 + 凹槽吸附（blur1.2 档可到 ~11–14%）"],
            ["错类率（三例均值）", "~2.4%", "1.07–2.53%", "三线性传播 + 凹槽吸附"],
            ["边界小岛数（三例）", "6 / 14 / 4", "0 / 1 / 0", "三线性概率传播"],
            ["后处理 mIoU（0EJBIPTC）", "0.4506", "0.8049", "restrict_to_voxel 修复"],
            ["新模型切割域 Dice（3 例）", "0.18–0.27（未切割）", "0.869 / 0.871", "prepare_crown_input 域对齐"],
            ["FDI 34 顶点数（01343APK）", "58（被删光）", "4,808", "后处理顺序修复"],
            ["12.stl 输出", "7 个碎片 / 报错", "13 颗完整牙", "三角汤焊接 + 凹度修复"],
            ["输入有效分辨率", "≈64³（塌缩）", "128³（设计值）", "voxelizer floor 修复"],
        ],
        widths=[5.6, 3.2, 3.4, 4.0],
    )
    para(doc, "注：误涂 <15% 验收线在 blur=1.2 档（漏涂换误涂）可达成；"
              "默认档（blur=0.7 + 凹槽吸附）为均衡档。不同模型版本间数字不可直接横比。",
         size=9, color=(0x55, 0x55, 0x55))

    # ---------- 四、机制结论 ----------
    heading(doc, "四、关键机制结论（含否定结果）", 1)
    bullet(doc, "本期最大单项收益来自「删掉错误的后处理」而非加新模块——"
                "restrict_to_voxel 清掉的 90% 是正确预测。归因先行避免了在错误层面"
                "（几何约束、升分辨率）上花力气。",
           bold_prefix="归因优先：")
    bullet(doc, "幻影类是高置信幻觉、牙龈误涂 ~33% 是标签壳几何所致、牙缝锯齿是二值化信息丢失——"
                "三者的共同结论是后处理有天花板（锯齿上限 8%、误涂验收线卡在 15%），"
                "治本全部在训练侧（标签壳、类平衡、输入通道/分辨率）。",
           bold_prefix="后处理天花板：")
    bullet(doc, "旧模型下 round 映射更优是「补偿半体素偏移」的假象，新模型下 floor 反超 +4pp——"
                "任何映射/参数的「最优」都绑定具体模型，换模型必须重标定。",
           bold_prefix="标定绑定模型：")
    bullet(doc, "法线 / 角亏曲率等几何约束作判别特征 AUC 仅 0.40~0.53（≈抛硬币）不可用，"
                "但凹度作输入通道可分性 91%——同一信号，用法不同价值完全不同。",
           bold_prefix="否定结果的价值：")
    bullet(doc, "无标注锚点三路全废（Stage 2 临床无标注切割暂不实施）；"
                "weld_mesh_vertices 会重排序，任何 GT 对比脚本必须过 inv 映射（曾出 6% 假崩）。",
           bold_prefix="踩坑备忘：")

    # ---------- 五、遗留问题与下一步 ----------
    heading(doc, "五、遗留问题与下一步计划", 1)
    make_table(
        doc,
        ["#", "遗留问题", "计划（建议）"],
        [
            ["1", "牙龈误涂默认档仍 ~21%，未达 <15% 线", "训练侧内偏壳 / max_dist 收紧（薄标签路线继续）"],
            ["2", "幻影类（class 4 空域幻影、class 9 大斑块）", "缺牙硬负样本 / 类平衡 / 位置先验（训练侧设计）"],
            ["3", "缝残余错类 ~1%（接触壁 128³ 量化）", "256³ 分辨率评估（显存 ×8，需在有效 128³ 基线上重评）"],
            ["4", "Stage 2：临床无标注文件的切割锚点", "用户已确认本轮先不做；三路否定结论存档备查"],
            ["5", "本地 data/processed/train 缺 _curv.npy（重训在云端）", "同步双通道训练数据，恢复本地可训练性"],
            ["6", "工作区未提交改动（synth_crown_only / 查看器等）", "整理后提交归档"],
        ],
        widths=[0.9, 6.3, 8.2],
    )

    # ---------- 附 ----------
    heading(doc, "附：本期主要提交索引（git）", 1)
    make_table(
        doc,
        ["日期", "提交", "内容"],
        [
            ["10.02", "05d6027", "初始提交：CBCT 牙齿 3D 分割系统（35 文件 / 9,628 行）"],
            ["10.03", "244e848", "标签改造 v3：接触壁最近顶点归属（rule=nearest）"],
            ["10.03", "3a70dc9", "D 阶段重标定：薄标签模型 floor 映射胜出并上线"],
            ["10.03", "63570ee", "修复 voxelizer 重映射塌缩：round 银行家舍入 → floor"],
            ["10.03", "03a7a71", "传播升级：三线性概率传播成为默认"],
            ["10.03", "f43da00", "凹槽吸附切缝：牙↔牙 + 牙↔牙龈边界吸附到 mesh 凹槽"],
            ["10.05", "f95c099", "牙冠域切割集成进预处理管线（默认开启）"],
            ["10.05", "8baa631", "UI：查看预处理 / 切割预览按钮"],
            ["10.05", "dbc6783", "跨域差异诊断脚本"],
            ["10.06", "019db86", "修复后处理顺序：距离过滤先于 keep_largest"],
            ["10.06", "0287139", "推理端补牙冠域切割 + 无标注放行 + 误涂重标定"],
            ["10.06", "4d20062", "四个诊断脚本：口径对照 / 幻影定位 / 后处理标定 / 锯齿归因"],
            ["10.07", "602445c", "新增凹度通道：双通道输入治牙缝锯齿"],
            ["10.07", "65a8692", "修复三角汤网格致凹度通道恒零：上传 STL 只切出碎片"],
        ],
        widths=[1.6, 2.2, 11.6],
        font_size=9,
    )
    para(doc, "另有 10.01 当日完成的三层改进标定、端区薄保护、STL 焊接修复与重训方案定稿，"
              "发生在仓库初始化（10.02）之前，无对应提交记录，内容见正文阶段 1。",
         size=9, color=(0x55, 0x55, 0x55))

    out = r"d:\RE.0\组会报告_牙齿分割进展_2026-10-01至10-07.docx"
    doc.save(out)
    print("saved:", out)


if __name__ == "__main__":
    main()
