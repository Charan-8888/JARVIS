"""
JARVIS Built-in Plugin: Calculator
Evaluates safe mathematical expressions without using eval().
Say "calculate 2 + 2", "what is 15% of 200", "square root of 144", etc.
"""

import ast
import math
import operator
import re
from plugins import plugin

# ── Safe evaluation ───────────────────────────────────────

_OPERATORS = {
    ast.Add:      operator.add,
    ast.Sub:      operator.sub,
    ast.Mult:     operator.mul,
    ast.Div:      operator.truediv,
    ast.Pow:      operator.pow,
    ast.Mod:      operator.mod,
    ast.FloorDiv: operator.floordiv,
    ast.USub:     operator.neg,
    ast.UAdd:     operator.pos,
}

_SAFE_FUNCS = {
    "sqrt":  math.sqrt,
    "abs":   abs,
    "ceil":  math.ceil,
    "floor": math.floor,
    "round": round,
    "log":   math.log,
    "log10": math.log10,
    "sin":   math.sin,
    "cos":   math.cos,
    "tan":   math.tan,
    "pi":    math.pi,
    "e":     math.e,
}


def _safe_eval(node):
    """Recursively evaluate an AST node using only whitelisted operations."""
    if isinstance(node, ast.Expression):
        return _safe_eval(node.body)
    elif isinstance(node, ast.Constant):
        if isinstance(node.value, (int, float)):
            return node.value
        raise ValueError(f"Unsupported constant: {node.value}")
    elif isinstance(node, ast.Name):
        if node.id in _SAFE_FUNCS:
            return _SAFE_FUNCS[node.id]
        raise ValueError(f"Unknown name: {node.id}")
    elif isinstance(node, ast.BinOp):
        op = _OPERATORS.get(type(node.op))
        if op is None:
            raise ValueError(f"Unsupported operator: {node.op}")
        return op(_safe_eval(node.left), _safe_eval(node.right))
    elif isinstance(node, ast.UnaryOp):
        op = _OPERATORS.get(type(node.op))
        if op is None:
            raise ValueError(f"Unsupported unary op: {node.op}")
        return op(_safe_eval(node.operand))
    elif isinstance(node, ast.Call):
        func = _safe_eval(node.func)
        if not callable(func):
            raise ValueError("Not a callable")
        args = [_safe_eval(a) for a in node.args]
        return func(*args)
    else:
        raise ValueError(f"Unsupported AST node: {type(node).__name__}")


def _evaluate(expr: str) -> float:
    """Parse and evaluate a math expression string safely."""
    tree = ast.parse(expr, mode="eval")
    return _safe_eval(tree)


# ── Preprocessing helpers ─────────────────────────────────

def _preprocess(text: str) -> str:
    """
    Normalise spoken math expressions to evaluable Python syntax.
    E.g. "15 percent of 200" → "15/100*200"
         "square root of 144" → "sqrt(144)"
         "2 to the power of 8" → "2**8"
    """
    t = text.lower().strip()

    # Extract the expression part
    t = re.sub(
        r"^(?:what(?:'s| is)|calculate|compute|solve|evaluate|how much is)\s*", "", t, flags=re.I
    ).strip()

    # Percentage: "15% of 200" → "15/100*200"
    t = re.sub(r"(\d+(?:\.\d+)?)\s*%\s*of\s*(\d+(?:\.\d+)?)", r"(\1/100)*\2", t)
    # Percentage standalone: "15%" → "15/100"
    t = re.sub(r"(\d+(?:\.\d+)?)\s*%", r"(\1/100)", t)

    # Square root: "square root of 144" → "sqrt(144)"
    t = re.sub(r"square root of\s+(\d+(?:\.\d+)?)", r"sqrt(\1)", t)
    t = re.sub(r"sqrt\s+(\d+(?:\.\d+)?)", r"sqrt(\1)", t)

    # Power: "2 to the power of 8" → "2**8"
    t = re.sub(r"(\d+(?:\.\d+)?)\s+to the power of\s+(\d+(?:\.\d+)?)", r"\1**\2", t)
    t = re.sub(r"(\d+(?:\.\d+)?)\s*\^\s*(\d+(?:\.\d+)?)", r"\1**\2", t)

    # Remove trailing punctuation
    t = t.rstrip("?.!")
    return t


def _format_result(value: float) -> str:
    """Format a result cleanly: prefer int when possible."""
    if isinstance(value, float) and value.is_integer() and abs(value) < 1e15:
        return str(int(value))
    return f"{value:.6g}"


# ── Plugin handler ────────────────────────────────────────

@plugin(
    name="calculator",
    patterns=[
        r"\b(calculate|compute|solve|evaluate)\b",
        r"\bwhat(?:'s| is)\s+[\d\s\+\-\*\/\^\(\)\.%]+",
        r"\b(\d+(?:\.\d+)?)\s*([\+\-\*\/\^]|\*\*)\s*(\d+(?:\.\d+)?)\b",
        r"\b(\d+(?:\.\d+)?)\s*%\s*of\s+\d",
        r"\bsquare root of\b",
        r"\b(\d+)\s+to the power of\s+(\d+)\b",
    ],
    description="Evaluates mathematical expressions safely.",
    priority=5,
)
def handle_calculator(text: str, match) -> str:
    expr = _preprocess(text)
    if not expr:
        return "Please provide a mathematical expression."
    try:
        result = _evaluate(expr)
        return f"The answer is {_format_result(result)}."
    except ZeroDivisionError:
        return "That expression involves division by zero."
    except Exception as exc:
        return f"I couldn't evaluate that expression: {exc}"
