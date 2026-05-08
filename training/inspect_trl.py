import inspect
from trl import SFTTrainer, SFTConfig
from transformers import TrainingArguments

print("=== SFTConfig params (subset) ===")
for name, p in inspect.signature(SFTConfig.__init__).parameters.items():
    if any(k in name for k in ['seq', 'pack', 'text', 'dataset', 'eval', 'process', 'token', 'collat']):
        print(f"  {name}: default={p.default!r}")

print("\n=== SFTTrainer.__init__ params ===")
for name, p in inspect.signature(SFTTrainer.__init__).parameters.items():
    print(f"  {name}")

print("\n=== TrainingArguments eval param name ===")
for name in inspect.signature(TrainingArguments.__init__).parameters:
    if 'eval' in name.lower():
        print(f"  {name}")
