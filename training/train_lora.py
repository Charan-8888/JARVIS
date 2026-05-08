"""
JARVIS – LoRA Training Pipeline  (v3 – trl 1.3.0 + transformers 5.x)
======================================================================
Correct API for:
  • trl >= 0.12.0        → processing_class= (not tokenizer=)
  • trl >= 0.9.0         → SFTConfig required (not TrainingArguments)
  • transformers >= 4.46 → eval_strategy= (not evaluation_strategy=)
  • Pre-tokenized data   → dataset_kwargs={"skip_prepare_dataset": True}

Usage:
  python training/train_lora.py
  python training/train_lora.py --epochs 5 --rank 32
  python training/train_lora.py --no-4bit   (if bitsandbytes issues)
"""

import json
import os
import sys
import argparse
from pathlib import Path
from datetime import datetime

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# ── Must be set BEFORE any torch / transformers import ───────
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
os.environ.setdefault("WANDB_DISABLED", "true")

# ── Windows UTF-8 Patch ──────────────────────────────────────
# Forces pathlib to use utf-8 by default. This fixes issues where
# HuggingFace/TRL try to read .jinja templates on Windows without
# explicitly specifying encoding="utf-8" (causing cp1252 errors).
import pathlib
_orig_read_text = pathlib.Path.read_text
def _utf8_read_text(self, encoding=None, errors=None, newline=None):
    return _orig_read_text(self, encoding="utf-8" if encoding is None else encoding, errors=errors, newline=newline)
pathlib.Path.read_text = _utf8_read_text

# ── Torchvision guard (patches mismatched torchvision stub) ──
def _patch_torchvision():
    try:
        import torchvision  # noqa: F401 – just test the import
    except (RuntimeError, ImportError):
        import types, sys
        stub = types.ModuleType("torchvision")
        stub.io = types.ModuleType("torchvision.io")
        sys.modules["torchvision"]    = stub
        sys.modules["torchvision.io"] = stub.io
        print("[INFO] torchvision patched (version mismatch – harmless for text LoRA)\n")

_patch_torchvision()

# ═══════════════════════════════════════════════════════════
# Defaults
# ═══════════════════════════════════════════════════════════
DEFAULTS = {
    "model":        "Qwen/Qwen2.5-1.5B-Instruct",
    "dataset":      str(ROOT / "dataset" / "jarvis_train.json"),
    "output_dir":   str(ROOT / "lora"),
    "run_name":     None,
    "rank":         16,
    "alpha":        32,
    "dropout":      0.05,
    "target":       "all-linear",
    "epochs":       3,
    "batch_size":   2,
    "grad_accum":   4,
    "lr":           2e-4,
    "warmup_ratio": 0.03,
    "max_seq_len":  512,
    "load_in_4bit": True,
    "val_split":    0.05,
    "seed":         42,
    "save_steps":   100,
    "log_steps":    10,
}

SYSTEM_PROMPT = (
    "You are JARVIS, a local AI voice assistant. "
    "Interpret commands and respond with structured actions or natural language answers."
)

def format_prompt(instruction: str, inp: str = "", output: str = "") -> str:
    user_part = f"{instruction}\n\nContext: {inp}" if inp.strip() else instruction
    prompt = (
        f"<|im_start|>system\n{SYSTEM_PROMPT}<|im_end|>\n"
        f"<|im_start|>user\n{user_part}<|im_end|>\n"
        f"<|im_start|>assistant\n"
    )
    if output:
        prompt += output + "<|im_end|>"
    return prompt


# ═══════════════════════════════════════════════════════════
# Training
# ═══════════════════════════════════════════════════════════
def train(cfg: dict) -> None:
    import torch
    from datasets import Dataset
    from transformers import (
        AutoModelForCausalLM,
        AutoTokenizer,
        BitsAndBytesConfig,
    )
    from peft import LoraConfig, TaskType, get_peft_model, prepare_model_for_kbit_training
    from trl import SFTTrainer, SFTConfig

    # ── Banner ──────────────────────────────────────────────
    cuda_ok = torch.cuda.is_available()
    print("=" * 62)
    print("  JARVIS LoRA Training Pipeline  (v3)")
    print("=" * 62)
    print(f"  Model       : {cfg['model']}")
    print(f"  Rank/Alpha  : {cfg['rank']}/{cfg['alpha']}")
    print(f"  Epochs      : {cfg['epochs']}")
    print(f"  Batch       : {cfg['batch_size']} x {cfg['grad_accum']} = {cfg['batch_size']*cfg['grad_accum']} effective")
    print(f"  4-bit QLoRA : {cfg['load_in_4bit'] and cuda_ok}")
    print(f"  CUDA        : {cuda_ok}")
    if cuda_ok:
        gpu = torch.cuda.get_device_properties(0)
        print(f"  GPU         : {gpu.name}  ({gpu.total_memory/1024**3:.1f} GB VRAM)")
    print("=" * 62)

    # ── 1. Load dataset ─────────────────────────────────────
    dpath = Path(cfg["dataset"])
    if not dpath.exists():
        sys.exit(f"[ERROR] Dataset not found: {dpath}\n  Run: python dataset/generate_dataset.py")

    with open(dpath, "r", encoding="utf-8") as f:
        raw = json.load(f)
    print(f"\n[1/5] Loaded {len(raw):,} samples")

    ds = Dataset.from_list(raw)
    if cfg["val_split"] > 0:
        sp       = ds.train_test_split(test_size=cfg["val_split"], seed=cfg["seed"])
        train_ds = sp["train"]
        val_ds   = sp["test"]
        print(f"       Train: {len(train_ds):,}  Val: {len(val_ds):,}")
    else:
        train_ds, val_ds = ds, None

    # ── 2. Tokenizer ────────────────────────────────────────
    print(f"\n[2/5] Loading tokenizer…")
    tokenizer = AutoTokenizer.from_pretrained(cfg["model"], trust_remote_code=True, padding_side="right")
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token

    # ── 3. Base model ───────────────────────────────────────
    print(f"\n[3/5] Loading base model…")
    use_4bit = cfg["load_in_4bit"] and cuda_ok
    bnb_cfg  = BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_quant_type="nf4",
        bnb_4bit_compute_dtype=torch.bfloat16,
        bnb_4bit_use_double_quant=True,
    ) if use_4bit else None

    model = AutoModelForCausalLM.from_pretrained(
        cfg["model"],
        quantization_config=bnb_cfg,
        device_map="auto" if cuda_ok else {"": "cpu"},
        trust_remote_code=True,
        torch_dtype=torch.bfloat16 if cuda_ok else torch.float32,
    )
    if use_4bit:
        model = prepare_model_for_kbit_training(model)
    model.config.use_cache = False

    # ── 4. LoRA ─────────────────────────────────────────────
    print(f"\n[4/5] Attaching LoRA adapters…")
    target = "all-linear" if cfg["target"] == "all-linear" else [m.strip() for m in cfg["target"].split(",")]
    lora_cfg = LoraConfig(
        task_type=TaskType.CAUSAL_LM,
        r=cfg["rank"],
        lora_alpha=cfg["alpha"],
        lora_dropout=cfg["dropout"],
        target_modules=target,
        bias="none",
    )
    model = get_peft_model(model, lora_cfg)
    model.print_trainable_parameters()

    # ── 5. Tokenise dataset ─────────────────────────────────
    print("\n       Tokenising…")
    def tokenize(ex):
        tok = tokenizer(
            format_prompt(ex["instruction"], ex.get("input", ""), ex["output"]),
            truncation=True, max_length=cfg["max_seq_len"], padding="max_length",
        )
        tok["labels"] = tok["input_ids"].copy()
        return tok

    train_tok = train_ds.map(tokenize, remove_columns=train_ds.column_names, num_proc=1)
    val_tok   = val_ds.map(tokenize,   remove_columns=val_ds.column_names,   num_proc=1) if val_ds else None

    # ── 6. Train ────────────────────────────────────────────
    run_name   = cfg["run_name"] or f"jarvis-lora-{datetime.now().strftime('%Y%m%d_%H%M')}"
    output_dir = Path(cfg["output_dir"]) / run_name
    output_dir.mkdir(parents=True, exist_ok=True)
    print(f"\n[5/5] Training → {output_dir}\n")

    # SFTConfig = TrainingArguments + SFT-specific params (trl >= 0.9)
    sft_cfg = SFTConfig(
        # ── Output / run ──────────────────────────────────
        output_dir=str(output_dir),
        run_name=run_name,
        # ── Loop ──────────────────────────────────────────
        num_train_epochs=cfg["epochs"],
        per_device_train_batch_size=cfg["batch_size"],
        gradient_accumulation_steps=cfg["grad_accum"],
        # ── Optimiser ─────────────────────────────────────
        learning_rate=cfg["lr"],
        warmup_steps=int((len(train_tok) / (cfg["batch_size"] * cfg["grad_accum"])) * cfg["epochs"] * cfg["warmup_ratio"]),
        lr_scheduler_type="cosine",
        optim="paged_adamw_8bit" if use_4bit else "adamw_torch",
        # ── Precision ─────────────────────────────────────
        fp16=False,
        bf16=cuda_ok,
        gradient_checkpointing=cuda_ok,
        # ── Logging / saving ──────────────────────────────
        logging_steps=cfg["log_steps"],
        save_strategy="steps",
        save_steps=cfg["save_steps"],
        # ── Evaluation ── (transformers 5.x: eval_strategy) ─
        eval_strategy="steps" if val_tok else "no",
        eval_steps=cfg["save_steps"] if val_tok else None,
        load_best_model_at_end=bool(val_tok),
        # ── Misc ──────────────────────────────────────────
        report_to="none",
        seed=cfg["seed"],
        dataloader_num_workers=0,       # Windows: must be 0
        remove_unused_columns=False,
        # ── SFT-specific ──────────────────────────────────
        max_length=cfg["max_seq_len"],
        packing=False,
        dataset_text_field=None,        # we supply pre-tokenized data
    )

    trainer = SFTTrainer(
        model=model,
        args=sft_cfg,
        train_dataset=train_tok,
        eval_dataset=val_tok,
        processing_class=tokenizer,     # trl >= 0.12: renamed from `tokenizer=`
    )

    trainer.train()

    # ── Save ────────────────────────────────────────────────
    print(f"\n[✓] Saving adapter → {output_dir}")
    model.save_pretrained(str(output_dir))
    tokenizer.save_pretrained(str(output_dir))

    with open(output_dir / "training_config.json", "w") as f:
        json.dump({k: str(v) if isinstance(v, Path) else v for k, v in cfg.items()}, f, indent=2)

    print(f"\n{'='*62}")
    print(f"  Done!  Adapter saved to: {output_dir}")
    print(f"  Test : python training/test_model.py --lora \"{output_dir}\"")
    print(f"{'='*62}")


# ═══════════════════════════════════════════════════════════
# CLI
# ═══════════════════════════════════════════════════════════
def main():
    p = argparse.ArgumentParser(description="JARVIS LoRA Trainer")
    p.add_argument("--model",       default=DEFAULTS["model"])
    p.add_argument("--dataset",     default=DEFAULTS["dataset"])
    p.add_argument("--output",      default=DEFAULTS["output_dir"])
    p.add_argument("--run-name",    default=DEFAULTS["run_name"])
    p.add_argument("--rank",        type=int,   default=DEFAULTS["rank"])
    p.add_argument("--alpha",       type=int,   default=DEFAULTS["alpha"])
    p.add_argument("--dropout",     type=float, default=DEFAULTS["dropout"])
    p.add_argument("--target",      default=DEFAULTS["target"])
    p.add_argument("--epochs",      type=int,   default=DEFAULTS["epochs"])
    p.add_argument("--batch-size",  type=int,   default=DEFAULTS["batch_size"])
    p.add_argument("--grad-accum",  type=int,   default=DEFAULTS["grad_accum"])
    p.add_argument("--lr",          type=float, default=DEFAULTS["lr"])
    p.add_argument("--max-seq-len", type=int,   default=DEFAULTS["max_seq_len"])
    p.add_argument("--no-4bit",     action="store_true")
    p.add_argument("--val-split",   type=float, default=DEFAULTS["val_split"])
    p.add_argument("--seed",        type=int,   default=DEFAULTS["seed"])
    args = p.parse_args()

    train({
        "model":        args.model,
        "dataset":      args.dataset,
        "output_dir":   args.output,
        "run_name":     args.run_name,
        "rank":         args.rank,
        "alpha":        args.alpha,
        "dropout":      args.dropout,
        "target":       args.target,
        "epochs":       args.epochs,
        "batch_size":   args.batch_size,
        "grad_accum":   args.grad_accum,
        "lr":           args.lr,
        "max_seq_len":  args.max_seq_len,
        "load_in_4bit": not args.no_4bit,
        "val_split":    args.val_split,
        "seed":         args.seed,
        "save_steps":   DEFAULTS["save_steps"],
        "log_steps":    DEFAULTS["log_steps"],
        "warmup_ratio": DEFAULTS["warmup_ratio"],
        "run_name":     args.run_name,
    })

if __name__ == "__main__":
    main()
