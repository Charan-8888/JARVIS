"""
JARVIS – Autonomous Agent Mode
Multi-step task planner that breaks a high-level goal into sub-steps,
executes each one, observes the result, and adapts the plan.

Architecture:
    User Goal
        │
        ▼
    [Planner]       ← AI generates an ordered step list
        │
        ▼ (loop)
    [Executor]      ← runs each step via the command router
        │
        ▼
    [Observer]      ← records outcome, decides continue/retry/abort
        │
        ▼
    [Reflector]     ← summarises what was done and what's left

Usage:
    from brain.agent import Agent
    agent = Agent(ai_engine, reasoner, stm, ltm)
    summary = agent.run("Research Python asyncio and save a summary to a file")
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from typing import Callable, Optional

from utils.helpers import logger


# ── Data structures ───────────────────────────────────────

@dataclass
class Step:
    index:      int
    description: str
    status:     str = "pending"    # pending | running | done | failed | skipped
    result:     str = ""
    retries:    int = 0


@dataclass
class AgentState:
    goal:       str
    steps:      list[Step]          = field(default_factory=list)
    completed:  list[str]           = field(default_factory=list)
    iteration:  int                 = 0
    max_iter:   int                 = 20
    start_time: float               = field(default_factory=time.time)


# ── Prompts ───────────────────────────────────────────────

_PLAN_PROMPT = """\
You are JARVIS, an autonomous AI assistant.
The user wants to accomplish the following goal:

  GOAL: {goal}

Break this goal into a numbered list of concrete, executable steps.
Each step must be a short imperative sentence (≤ 15 words).
Output ONLY the numbered list — no preamble, no explanation.

Example format:
1. Open the Chrome browser
2. Search Google for "Python asyncio tutorial"
3. Create a file named asyncio_notes.txt on the Desktop
4. Write a 3-sentence summary of asyncio into the file
"""

_STEP_PROMPT = """\
You are JARVIS executing step {index} of a multi-step task.

GOAL: {goal}

COMPLETED SO FAR:
{completed}

CURRENT STEP: {step}

Execute this step. Respond with ONE of:
  ACTION: <a short JARVIS command to execute, e.g. "open chrome" or "create file notes.txt">
  ANSWER: <a direct text answer or result if no system action is needed>
  DONE: <explanation if the goal is already satisfied and no more steps are needed>

Reply with ONLY the chosen line. No preamble.
"""

_REFLECT_PROMPT = """\
You are JARVIS. You have just completed an autonomous task.

GOAL: {goal}

STEPS EXECUTED:
{steps_summary}

Write a concise 2-3 sentence summary of what was accomplished and any caveats.
Speak in first person, as JARVIS. Plain English, no markdown.
"""


# ── Agent ─────────────────────────────────────────────────

class Agent:
    """
    Autonomous multi-step task planner and executor.

    Args:
        ai:         AIEngine instance.
        reasoner:   ReasoningEngine for parsing ACTION commands.
        dispatcher: Callable(text) → str — the process_input / command router.
        on_step:    Optional callback(step_index, description, result) for UI updates.
        max_iter:   Safety cap on total steps executed.
        max_retries: How many times to retry a failed step before skipping.
    """

    def __init__(
        self,
        ai,
        reasoner,
        dispatcher: Callable[[str], str],
        on_step: Optional[Callable[[int, str, str], None]] = None,
        max_iter: int = 20,
        max_retries: int = 2,
    ) -> None:
        self._ai         = ai
        self._reasoner   = reasoner
        self._dispatch   = dispatcher
        self._on_step    = on_step
        self._max_iter   = max_iter
        self._max_retries = max_retries

    # ── Public API ─────────────────────────────────────────

    def run(self, goal: str) -> str:
        """
        Execute an autonomous agent loop for the given goal.

        Returns a human-readable summary of what was accomplished.
        """
        logger.info(f"[Agent] Starting autonomous task: {goal!r}")
        state = AgentState(goal=goal, max_iter=self._max_iter)

        # 1. Plan
        state.steps = self._plan(goal)
        if not state.steps:
            return "I couldn't break that goal into actionable steps. Please try rephrasing."

        logger.info(f"[Agent] Plan generated: {len(state.steps)} steps")
        for s in state.steps:
            logger.debug(f"  Step {s.index}: {s.description}")

        # 2. Execute
        for step in state.steps:
            if state.iteration >= state.max_iter:
                logger.warning("[Agent] Max iterations reached — stopping.")
                break

            step.status = "running"
            state.iteration += 1
            result = self._execute_step(step, state)
            step.result = result

            if result == "__STOP__":
                step.status = "done"
                break
            elif result.startswith("__FAILED__"):
                step.status = "failed"
                logger.warning(f"[Agent] Step {step.index} failed: {result}")
            else:
                step.status = "done"
                state.completed.append(f"Step {step.index}: {step.description} → {result[:120]}")

            if self._on_step:
                self._on_step(step.index, step.description, result)

            # Small delay between steps to be polite to the system
            time.sleep(0.2)

        # 3. Reflect
        return self._reflect(state)

    # ── Planning ───────────────────────────────────────────

    def _plan(self, goal: str) -> list[Step]:
        """Ask the AI to produce an ordered list of steps."""
        prompt = _PLAN_PROMPT.format(goal=goal)
        try:
            raw = self._ai.chat(prompt, force_model="main")
        except Exception as exc:
            logger.error(f"[Agent] Planning failed: {exc}")
            return []

        steps = []
        for line in raw.splitlines():
            m = re.match(r"^\s*(\d+)[.)]\s*(.+)", line)
            if m:
                steps.append(Step(index=int(m.group(1)), description=m.group(2).strip()))

        return steps

    # ── Step Execution ─────────────────────────────────────

    def _execute_step(self, step: Step, state: AgentState) -> str:
        """
        Ask the AI how to execute this step, then route accordingly.
        """
        completed_str = "\n".join(state.completed) if state.completed else "None yet."
        prompt = _STEP_PROMPT.format(
            index=step.index,
            goal=state.goal,
            completed=completed_str,
            step=step.description,
        )

        for attempt in range(1 + self._max_retries):
            try:
                raw = self._ai.chat(prompt, force_model="main").strip()
                logger.debug(f"[Agent] Step {step.index} AI response: {raw[:120]}")
            except Exception as exc:
                logger.error(f"[Agent] AI call failed on step {step.index}: {exc}")
                return "__FAILED__ AI error"

            # Parse ACTION / ANSWER / DONE
            if raw.upper().startswith("ACTION:"):
                command = raw[len("ACTION:"):].strip()
                result = self._run_command(command)
                if not result.startswith("__FAILED__"):
                    return result
                # Retry on failure
                step.retries += 1
                logger.warning(f"[Agent] Step {step.index} attempt {attempt+1} failed, retrying…")
                time.sleep(0.5)
                continue

            elif raw.upper().startswith("ANSWER:"):
                return raw[len("ANSWER:"):].strip()

            elif raw.upper().startswith("DONE:"):
                return "__STOP__"

            else:
                # Treat the whole reply as an answer
                return raw

        return f"__FAILED__ after {self._max_retries + 1} attempts"

    def _run_command(self, command_text: str) -> str:
        """Route a command string through the JARVIS dispatcher."""
        try:
            result = self._dispatch(command_text)
            logger.info(f"[Agent] Command '{command_text[:60]}' → '{str(result)[:80]}'")
            return str(result) if result else "OK"
        except Exception as exc:
            logger.error(f"[Agent] Command dispatch failed: {exc}")
            return f"__FAILED__ {exc}"

    # ── Reflection ─────────────────────────────────────────

    def _reflect(self, state: AgentState) -> str:
        """Summarise what was accomplished."""
        steps_summary = "\n".join(
            f"  {s.index}. [{s.status.upper()}] {s.description}"
            + (f" → {s.result[:80]}" if s.result else "")
            for s in state.steps
        )
        elapsed = time.time() - state.start_time
        prompt = _REFLECT_PROMPT.format(goal=state.goal, steps_summary=steps_summary)
        try:
            summary = self._ai.chat(prompt, force_model="main")
        except Exception:
            done   = sum(1 for s in state.steps if s.status == "done")
            failed = sum(1 for s in state.steps if s.status == "failed")
            summary = (
                f"Task complete. {done} of {len(state.steps)} steps succeeded"
                + (f", {failed} failed" if failed else "")
                + f". Total time: {elapsed:.1f}s."
            )

        logger.info(f"[Agent] Task finished in {elapsed:.1f}s. Summary: {summary[:120]}")
        return summary

    # ── Utility ────────────────────────────────────────────

    def get_plan_text(self, goal: str) -> str:
        """Return just the plan as a formatted string (without executing)."""
        steps = self._plan(goal)
        if not steps:
            return "Couldn't generate a plan."
        return "\n".join(f"{s.index}. {s.description}" for s in steps)
