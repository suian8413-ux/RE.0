# -*- coding: utf-8 -*-
"""阶段七：配置 B —— 裸 4B + NF4 底座上的 LoRA SFT（项目事实注入）。

设计要点：
  - 底座 Qwen3-VL-4B-Instruct 以 NF4 量化加载（与配置 A 同底座），LoRA 只挂语言侧
    （正则匹配 layers 路径，视觉塔全部冻结，防止视觉能力回退）；
  - 纯文本样本（messages 三元组），只对 assistant 段计算 loss（前缀 mask）；
  - 8GB 显存预算：batch=1 + grad_accum + gradient_checkpointing + paged_adamw_8bit；
  - 产出 adapter 至 models/sft/lora_v1/，训练曲线落盘 metrics json。

用法：
  D:/RE.0_vlm_spike/.venv/Scripts/python.exe evals/train_sft.py \
      [--epochs 3] [--rank 16] [--lr 1e-4] [--max-len 512]
"""
from __future__ import annotations

import argparse
import json
import math
import time
from pathlib import Path

import torch
from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training
from transformers import AutoProcessor, BitsAndBytesConfig

ROOT = Path(__file__).resolve().parents[1]
MODEL_PATH = ROOT.parent / "RE.0_vlm_spike" / "models" / "Qwen3-VL-4B-Instruct"
DATA_PATH = ROOT / "data" / "sft" / "project_kb_sft.json"
OUT_DIR = ROOT / "models" / "sft" / "lora_v1"

# 只匹配语言侧（transformers 5.x 结构为 model.language_model.layers.*），
# 视觉塔（model.visual.*，qkv/linear_fc1/fc2 命名）天然不命中。peft 用 fullmatch。
_TARGET_MODULES = (r".*language_model\.layers\..*\.(q_proj|k_proj|v_proj|"
                   r"o_proj|gate_proj|up_proj|down_proj)")


def _encode(processor, messages, add_generation_prompt: bool) -> list[int]:
    """transformers 5.20.2 的 Qwen3VLProcessor.apply_chat_template 即使
    tokenize=True 也返回 [文本]；因此显式两步：模板出文本 → tokenizer 编码。"""
    text = processor.apply_chat_template(
        messages, add_generation_prompt=add_generation_prompt,
        tokenize=False)
    if isinstance(text, list):
        text = "".join(str(t) for t in text)
    return processor.tokenizer(text, add_special_tokens=False)[
        "input_ids"]


def build_example(processor, system: str, user: str, assistant: str,
                  max_len: int):
    prefix = _encode(processor,
                     [{"role": "system", "content": system},
                      {"role": "user", "content": user}],
                     add_generation_prompt=True)
    full = _encode(processor,
                   [{"role": "system", "content": system},
                    {"role": "user", "content": user},
                    {"role": "assistant", "content": assistant}],
                   add_generation_prompt=False)
    full = full[:max_len]
    n_prefix = min(len(prefix), len(full))
    labels = [-100] * n_prefix + list(full[n_prefix:])
    if all(l == -100 for l in labels):
        return None
    pad = max_len - len(full)
    input_ids = full + [processor.tokenizer.pad_token_id] * pad
    labels = labels + [-100] * pad
    attn = [1] * len(full) + [0] * pad
    return {"input_ids": input_ids, "labels": labels,
            "attention_mask": attn}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--epochs", type=int, default=3)
    ap.add_argument("--rank", type=int, default=16)
    ap.add_argument("--alpha", type=int, default=32)
    ap.add_argument("--lr", type=float, default=1e-4)
    ap.add_argument("--max-len", type=int, default=512)
    ap.add_argument("--grad-accum", type=int, default=4)
    ap.add_argument("--val-split", type=float, default=0.0,
                    help="0~1；>0 时按类别分层切验证集并启用早停")
    ap.add_argument("--patience", type=int, default=1,
                    help="验证 loss 连续 N 个 epoch 不下降则停")
    ap.add_argument("--out", default=str(OUT_DIR))
    ap.add_argument("--data", default=str(DATA_PATH))
    args = ap.parse_args()

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    data = json.loads(Path(args.data).read_text(encoding="utf-8"))
    print(f"[sft] data = {args.data} ({len(data['items'])} items)")
    system = data["system"]

    bnb = BitsAndBytesConfig(
        load_in_4bit=True, bnb_4bit_quant_type="nf4",
        bnb_4bit_compute_dtype=torch.bfloat16,
        bnb_4bit_use_double_quant=True)
    print(f"[sft] loading base: {MODEL_PATH}")
    from transformers import AutoModelForImageTextToText
    model = AutoModelForImageTextToText.from_pretrained(
        str(MODEL_PATH), quantization_config=bnb,
        dtype=torch.bfloat16, device_map="cuda")
    processor = AutoProcessor.from_pretrained(str(MODEL_PATH))
    model.config.use_cache = False
    model = prepare_model_for_kbit_training(model)
    lora = LoraConfig(
        r=args.rank, lora_alpha=args.alpha, lora_dropout=0.05,
        bias="none", task_type="CAUSAL_LM",
        target_modules=_TARGET_MODULES)
    model = get_peft_model(model, lora)
    model.print_trainable_parameters()
    model.gradient_checkpointing_enable()
    model.enable_input_require_grads()

    examples = []
    cats: list[str] = []
    for item in data["items"]:
        ex = build_example(processor, system, item["user"],
                           item["assistant"], args.max_len)
        if ex is not None:
            examples.append(ex)
            cats.append(item.get("cat", "fact"))
    print(f"[sft] examples = {len(examples)}/{len(data['items'])}")

    val_examples: list = []
    if args.val_split > 0:
        # 按类别分层抽样验证集（确定性：每类尾取样例）
        by_cat: dict[str, list[int]] = {}
        for i, c in enumerate(cats):
            by_cat.setdefault(c, []).append(i)
        val_idx = set()
        for c, idxs in by_cat.items():
            k = max(1, round(len(idxs) * args.val_split))
            val_idx.update(idxs[-k:])
        val_examples = [examples[i] for i in sorted(val_idx)]
        examples = [ex for i, ex in enumerate(examples)
                    if i not in val_idx]
        print(f"[sft] train = {len(examples)}, val = {len(val_examples)}")

    optimizer = torch.optim.AdamW(
        (p for p in model.parameters() if p.requires_grad),
        lr=args.lr, weight_decay=0.0)
    n_steps = math.ceil(len(examples) / args.grad_accum) * args.epochs
    warmup = max(3, int(0.05 * n_steps))
    sched = torch.optim.lr_scheduler.LambdaLR(
        optimizer, lambda s: min(1.0, (s + 1) / warmup)
        if s < warmup else 0.5 * (1 + math.cos(
            math.pi * (s - warmup) / max(1, n_steps - warmup))))

    def eval_loss(rows: list) -> float:
        model.eval()
        total = 0.0
        with torch.no_grad():
            for ex in rows:
                ids = torch.tensor([ex["input_ids"]], device="cuda")
                lab = torch.tensor([ex["labels"]], device="cuda")
                att = torch.tensor([ex["attention_mask"]], device="cuda")
                out = model(input_ids=ids, attention_mask=att,
                            labels=lab)
                total += out.loss.item()
        model.train()
        return total / max(1, len(rows))

    curve, t0, step = [], time.time(), 0
    best_val, bad_epochs, best_saved = float("inf"), 0, False
    model.train()
    for epoch in range(args.epochs):
        order = torch.randperm(len(examples)).tolist()
        running = 0.0
        optimizer.zero_grad(set_to_none=True)
        for i, idx in enumerate(order):
            ex = examples[idx]
            ids = torch.tensor([ex["input_ids"]], device="cuda")
            lab = torch.tensor([ex["labels"]], device="cuda")
            att = torch.tensor([ex["attention_mask"]], device="cuda")
            out = model(input_ids=ids, attention_mask=att, labels=lab)
            (out.loss / args.grad_accum).backward()
            running += out.loss.item()
            if (i + 1) % args.grad_accum == 0 or i + 1 == len(order):
                torch.nn.utils.clip_grad_norm_(
                    (p for p in model.parameters() if p.requires_grad), 1.0)
                optimizer.step()
                sched.step()
                optimizer.zero_grad(set_to_none=True)
                step += 1
                if step % 5 == 0 or step == n_steps:
                    mean = running / (i + 1)
                    vram = torch.cuda.max_memory_allocated() / 1024**3
                    print(f"[sft] epoch={epoch+1} step={step}/{n_steps} "
                          f"loss={mean:.4f} lr={sched.get_last_lr()[0]:.2e} "
                          f"vram={vram:.2f}GB")
                    curve.append({"step": step, "loss": round(mean, 4),
                                  "vram_gb": round(vram, 2)})
        print(f"[sft] epoch {epoch+1}/{args.epochs} done, "
              f"mean_loss={running/len(order):.4f}")
        entry = {"epoch": epoch + 1,
                 "loss": round(running / len(order), 4)}
        if val_examples:
            vl = eval_loss(val_examples)
            entry["val_loss"] = round(vl, 4)
            print(f"[sft] epoch {epoch+1} val_loss={vl:.4f}")
            if vl < best_val - 1e-4:
                best_val, bad_epochs = vl, 0
                model.save_pretrained(str(out_dir))
                best_saved = True
                print(f"[sft] best adapter saved (val_loss={vl:.4f})")
            else:
                bad_epochs += 1
                if bad_epochs > args.patience:
                    print(f"[sft] early stop at epoch {epoch+1} "
                          f"(best val_loss={best_val:.4f})")
                    curve.append(entry)
                    break
        curve.append(entry)

    if not best_saved:
        model.save_pretrained(str(out_dir))
    processor.save_pretrained(str(out_dir))
    (out_dir / "train_curve.json").write_text(json.dumps({
        "config": vars(args), "n_examples": len(examples),
        "n_steps": n_steps, "elapsed_s": round(time.time() - t0, 1),
        "curve": curve}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[sft] saved adapter -> {out_dir}")
    print(f"[sft] elapsed = {time.time()-t0:.0f}s")


if __name__ == "__main__":
    main()
