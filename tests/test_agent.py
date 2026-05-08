"""
Tests for the JARVIS autonomous agent (brain/agent.py).
All Ollama and dispatcher calls are mocked — runs fully offline.
"""

import pytest
from unittest.mock import MagicMock

from brain.agent import Agent, Step, AgentState
from brain.reasoning import ReasoningEngine


# ── Helpers ───────────────────────────────────────────────

def _ai(*responses):
    m = MagicMock()
    m.chat.side_effect = list(responses)
    return m

def _dispatcher(ret="OK"):
    return MagicMock(return_value=ret)


# ── Step / AgentState dataclasses ─────────────────────────

def test_step_defaults():
    s = Step(index=1, description="Open Chrome")
    assert s.status == "pending"
    assert s.result == ""
    assert s.retries == 0

def test_agent_state_defaults():
    state = AgentState(goal="do something")
    assert state.steps == []
    assert state.iteration == 0
    assert state.max_iter == 20


# ── Planning ──────────────────────────────────────────────

def test_plan_parses_numbered_list():
    ai = _ai("1. Open Chrome\n2. Search Python\n3. Close Chrome")
    agent = Agent(ai, MagicMock(), _dispatcher())
    steps = agent._plan("goal")
    assert len(steps) == 3
    assert steps[0].description == "Open Chrome"
    assert steps[2].index == 3

def test_plan_empty_response_returns_no_steps():
    ai = _ai("Here is some prose without numbers.")
    agent = Agent(ai, MagicMock(), _dispatcher())
    assert agent._plan("goal") == []

def test_plan_ai_exception_returns_empty():
    ai = MagicMock()
    ai.chat.side_effect = RuntimeError("Ollama offline")
    agent = Agent(ai, MagicMock(), _dispatcher())
    assert agent._plan("goal") == []


# ── Step execution ────────────────────────────────────────

def _state(goal="test"):
    return AgentState(goal=goal)

def test_execute_action_routes_dispatcher():
    d = _dispatcher("Chrome opened.")
    ai = _ai("ACTION: open chrome")
    agent = Agent(ai, MagicMock(), d)
    result = agent._execute_step(Step(1, "Open Chrome"), _state())
    d.assert_called_once_with("open chrome")
    assert result == "Chrome opened."

def test_execute_answer_returns_directly():
    ai = _ai("ANSWER: Paris is the capital of France.")
    agent = Agent(ai, MagicMock(), _dispatcher())
    result = agent._execute_step(Step(1, "Capital?"), _state())
    assert "Paris" in result

def test_execute_done_returns_stop():
    ai = _ai("DONE: Already satisfied.")
    agent = Agent(ai, MagicMock(), _dispatcher())
    assert agent._execute_step(Step(1, "step"), _state()) == "__STOP__"

def test_execute_fallback_returns_raw():
    ai = _ai("Some unformatted reply about Python.")
    agent = Agent(ai, MagicMock(), _dispatcher())
    result = agent._execute_step(Step(1, "Tell me about Python"), _state())
    assert "Python" in result

def test_execute_retries_on_failed_action():
    d = MagicMock(side_effect=["__FAILED__ err", "__FAILED__ err", "Success"])
    ai = _ai("ACTION: do thing", "ACTION: do thing", "ACTION: do thing")
    agent = Agent(ai, MagicMock(), d, max_retries=2)
    result = agent._execute_step(Step(1, "Do it"), _state())
    assert result == "Success"


# ── Full run ──────────────────────────────────────────────

def test_run_single_step():
    ai = _ai("1. Answer the question", "ANSWER: 42", "Task completed.")
    agent = Agent(ai, MagicMock(), _dispatcher())
    result = agent.run("What is 6*7?")
    assert isinstance(result, str) and len(result) > 0

def test_run_empty_plan_is_graceful():
    ai = _ai("No numbers here.")
    agent = Agent(ai, MagicMock(), _dispatcher())
    result = agent.run("do something")
    assert "plan" in result.lower() or "couldn't" in result.lower()

def test_on_step_callback_invoked():
    ai = _ai("1. Do the thing", "ANSWER: done", "Summary.")
    cb = MagicMock()
    agent = Agent(ai, MagicMock(), _dispatcher(), on_step=cb)
    agent.run("goal")
    cb.assert_called_once()
    assert cb.call_args[0][0] == 1   # step index


# ── get_plan_text ─────────────────────────────────────────

def test_get_plan_text_formatted():
    ai = _ai("1. Open Chrome\n2. Search Python")
    agent = Agent(ai, MagicMock(), _dispatcher())
    text = agent.get_plan_text("research Python")
    assert "Open Chrome" in text

def test_get_plan_text_empty():
    ai = _ai("No plan.")
    agent = Agent(ai, MagicMock(), _dispatcher())
    text = agent.get_plan_text("something")
    assert text  # not empty


# ── Reasoning engine – agent classification ───────────────

class TestAgentReasoning:
    def setup_method(self):
        self.r = ReasoningEngine()

    def test_explicit_agent_prefix(self):
        i = self.r.classify("agent: research Python asyncio")
        assert i.type == "agent"
        assert i.action == "run_agent"
        assert "Python asyncio" in i.args["goal"]

    def test_plan_prefix(self):
        i = self.r.classify("plan how to organise my desktop files")
        assert i.type == "agent"

    def test_autonomously_prefix(self):
        i = self.r.classify("autonomously create a project folder structure")
        assert i.type == "agent"

    def test_describe_screen_intent(self):
        i = self.r.classify("describe my screen")
        assert i.action == "describe_screen"

    def test_list_plugins_intent(self):
        i = self.r.classify("list plugins")
        assert i.action == "list_plugins"
