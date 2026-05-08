"""
JARVIS Built-in Plugin: System Info
Demonstrates the plugin system.
Say "system info", "cpu usage", "ram usage", "disk space", etc.
"""

import psutil
from plugins import plugin


@plugin(
    name="system_info",
    patterns=[
        r"\b(system info|system status|pc stats)\b",
        r"\bcpu\s*(usage|load|speed|temp)?\b",
        r"\b(ram|memory)\s*(usage|free|available)?\b",
        r"\bdisk\s*(usage|space|free)?\b",
    ],
    description="Reports CPU, RAM, and disk usage.",
    priority=10,
)
def handle_system_info(text: str, match) -> str:
    t = text.lower()

    if "cpu" in t:
        pct = psutil.cpu_percent(interval=0.5)
        freq = psutil.cpu_freq()
        cores = psutil.cpu_count(logical=False)
        return (
            f"CPU is at {pct:.1f}% usage. "
            f"Running at {freq.current:.0f} MHz with {cores} physical cores."
        )

    if "ram" in t or "memory" in t:
        vm = psutil.virtual_memory()
        used  = vm.used  / 1e9
        total = vm.total / 1e9
        pct   = vm.percent
        return f"RAM usage: {used:.1f} GB used of {total:.1f} GB total ({pct:.1f}% used)."

    if "disk" in t:
        du = psutil.disk_usage("/")
        used  = du.used  / 1e9
        total = du.total / 1e9
        free  = du.free  / 1e9
        return f"Disk: {used:.1f} GB used, {free:.1f} GB free, {total:.1f} GB total."

    # General system info
    cpu  = psutil.cpu_percent(interval=0.5)
    vm   = psutil.virtual_memory()
    du   = psutil.disk_usage("/")
    return (
        f"System status — "
        f"CPU: {cpu:.1f}%, "
        f"RAM: {vm.percent:.1f}% used, "
        f"Disk: {du.percent:.1f}% used."
    )
