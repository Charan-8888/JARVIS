"""
JARVIS – LoRA Model Test Script
================================
Tests the trained LoRA adapter against a set of representative prompts
and compares outputs with the base model to demonstrate improvement.

Usage:
  python training/test_model.py
  python training/test_model.py --lora lora/jarvis-lora-20240501_1230
  python training/test_model.py --lora lora/my-run --interactive
"""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# ── Default test prompts ──────────────────────────────────
TEST_PROMPTS = [
    # App control
    "Open Telegram",
    "Launch VS Code",
    "Close Spotify",
    "Start Discord",
    # File management
    "Create a folder named AI Projects",
    "Create a Python file named main",
    "Delete the file report.txt",
    "List files on my Desktop",
    # Web
    "Search for machine learning tutorials",
    "Open github.com",
    "Find Python documentation online",
    # System
    "What time is it?",
    "Take a screenshot",
    "Set volume to 50",
    "Mute the volume",
    # Memory
    "Remember that my name is Alex",
    "What is my name?",
    # Chat (should NOT produce ACTION: lines)
    "What is Python?",
    "Tell me about machine learning",
    "Hello",
    "What can you do?",
]

SYSTEM_PROMPT = (
    "You are JARVIS, a local AI voice assistant. "
    "Interpret commands and respond with structured actions or natural language answers."
)


def format_prompt(instruction: str) -> str:
    """Format a single instruction prompt (no expected output)."""
    return (
        f"<|im_start|>system\n{SYSTEM_PROMPT}<|im_end|>\n"
        f"<|im_start|>user\n{instruction}<|im_end|>\n"
        f"<|im_start|>assistant\n"
    )


def run_inference(model, tokenizer, prompt: str, max_new_tokens: int = 128) -> str:
    import torch

    device = next(model.parameters()).device
    inputs = tokenizer(prompt, return_tensors="pt").to(device)

    with torch.no_grad():
        outputs = model.generate(
            **inputs,
            max_new_tokens=max_new_tokens,
            do_sample=False,
            temperature=1.0,
            pad_token_id=tokenizer.eos_token_id,
            eos_token_id=tokenizer.convert_tokens_to_ids("<|im_end|>"),
        )

    generated = outputs[0][inputs["input_ids"].shape[1]:]
    return tokenizer.decode(generated, skip_special_tokens=True).strip()


def load_lora_model(lora_path: str, base_model: str):
    """Load base model + LoRA adapter."""
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig
    from peft import PeftModel

    print(f"  Loading base model  : {base_model}")
    bnb_config = BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_quant_type="nf4",
        bnb_4bit_compute_dtype=torch.bfloat16,
        bnb_4bit_use_double_quant=True,
    )
    base = AutoModelForCausalLM.from_pretrained(
        base_model,
        quantization_config=bnb_config,
        device_map="auto",
        trust_remote_code=True,
    )
    tokenizer = AutoTokenizer.from_pretrained(base_model, trust_remote_code=True)

    print(f"  Loading LoRA adapter: {lora_path}")
    model = PeftModel.from_pretrained(base, lora_path)
    model.eval()
    return model, tokenizer


def load_base_model(base_model: str):
    """Load the base model without any adapter."""
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig

    print(f"  Loading base model (no adapter): {base_model}")
    bnb_config = BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_quant_type="nf4",
        bnb_4bit_compute_dtype=torch.bfloat16,
    )
    model = AutoModelForCausalLM.from_pretrained(
        base_model,
        quantization_config=bnb_config,
        device_map="auto",
        trust_remote_code=True,
    )
    tokenizer = AutoTokenizer.from_pretrained(base_model, trust_remote_code=True)
    model.eval()
    return model, tokenizer


def run_tests(cfg: dict) -> None:
    print("=" * 70)
    print("  JARVIS LoRA Test Suite")
    print("=" * 70)

    lora_path  = cfg["lora"]
    base_model = cfg["base_model"]
    compare    = cfg["compare"]

    # ── Load LoRA model ────────────────────────────────────
    print("\n[Loading LoRA model…]")
    lora_model, tokenizer = load_lora_model(lora_path, base_model)

    # ── Optionally load base model for comparison ──────────
    base_mdl = None
    if compare:
        print("\n[Loading base model for comparison…]")
        base_mdl, _ = load_base_model(base_model)

    # ── Run prompts ────────────────────────────────────────
    prompts = cfg.get("prompts") or TEST_PROMPTS
    print(f"\n{'='*70}")
    print(f"  Running {len(prompts)} test prompts")
    print(f"{'='*70}\n")

    results = []
    for i, instruction in enumerate(prompts, 1):
        prompt = format_prompt(instruction)
        lora_out = run_inference(lora_model, tokenizer, prompt, cfg["max_tokens"])

        row = {"instruction": instruction, "lora_output": lora_out}

        if compare and base_mdl:
            base_out = run_inference(base_mdl, tokenizer, prompt, cfg["max_tokens"])
            row["base_output"] = base_out

        results.append(row)

        print(f"[{i:02d}] User    : {instruction}")
        print(f"     LoRA    : {lora_out}")
        if compare and base_mdl:
            print(f"     Base    : {base_out}")
        print()

    # ── Save results ───────────────────────────────────────
    if cfg["save"]:
        import json
        out_path = Path(lora_path) / "test_results.json"
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(results, f, indent=2, ensure_ascii=False)
        print(f"[✓] Test results saved → {out_path}")

    # ── Simple accuracy metric ────────────────────────────
    action_prompts = [r for r in results if _is_command(r["instruction"])]
    correct = sum(1 for r in action_prompts if "ACTION:" in r["lora_output"])
    if action_prompts:
        pct = correct / len(action_prompts) * 100
        print(f"\n[Accuracy] ACTION: prefix present in {correct}/{len(action_prompts)} command prompts ({pct:.0f}%)")

    print("\n[Done]")


def _is_command(instruction: str) -> bool:
    """Heuristic: is this prompt expected to produce an ACTION: response?"""
    keywords = ("open ", "close ", "create ", "delete ", "search ",
                "launch ", "mute", "unmute", "screenshot", "shutdown",
                "restart", "sleep", "remember ", "forget ", "list files",
                "volume", "take a screenshot", "what time")
    return any(instruction.lower().startswith(k) or k in instruction.lower()
               for k in keywords)


def interactive_mode(cfg: dict) -> None:
    """REPL: type prompts and see LoRA responses in real time."""
    print("\n[JARVIS LoRA – Interactive Test]")
    print("  Type a command or question. Type 'quit' to exit.\n")

    lora_model, tokenizer = load_lora_model(cfg["lora"], cfg["base_model"])

    while True:
        try:
            user_input = input("You: ").strip()
        except (KeyboardInterrupt, EOFError):
            break
        if not user_input or user_input.lower() in ("quit", "exit", "stop"):
            break
        prompt   = format_prompt(user_input)
        response = run_inference(lora_model, tokenizer, prompt, cfg["max_tokens"])
        print(f"JARVIS: {response}\n")


def main():
    # Find the most recent LoRA run automatically
    default_lora = str(ROOT / "lora")
    lora_dir = Path(default_lora)
    if lora_dir.exists():
        runs = sorted(lora_dir.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True)
        if runs:
            default_lora = str(runs[0])

    parser = argparse.ArgumentParser(description="JARVIS LoRA Test Script")
    parser.add_argument("--lora",       default=default_lora,
                        help="Path to the trained LoRA adapter directory")
    parser.add_argument("--base-model", default="Qwen/Qwen2.5-1.5B-Instruct",
                        help="HuggingFace base model ID")
    parser.add_argument("--compare",    action="store_true",
                        help="Load base model too and show side-by-side comparison")
    parser.add_argument("--interactive",action="store_true",
                        help="Interactive REPL mode")
    parser.add_argument("--max-tokens", type=int, default=128,
                        help="Max new tokens per response (default: 128)")
    parser.add_argument("--no-save",    action="store_true",
                        help="Don't save test results JSON")
    args = parser.parse_args()

    cfg = {
        "lora":       args.lora,
        "base_model": args.base_model,
        "compare":    args.compare,
        "max_tokens": args.max_tokens,
        "save":       not args.no_save,
        "prompts":    None,  # None = use TEST_PROMPTS
    }

    if args.interactive:
        interactive_mode(cfg)
    else:
        run_tests(cfg)


if __name__ == "__main__":
    main()
