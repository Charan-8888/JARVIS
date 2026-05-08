"""
JARVIS Built-in Plugin: Jokes
A lighthearted plugin. Say "tell me a joke" or "joke please".
"""

import random
from plugins import plugin

_JOKES = [
    "Why do programmers prefer dark mode? Because light attracts bugs.",
    "A SQL query walks into a bar, walks up to two tables and asks... 'Can I join you?'",
    "Why was the JavaScript developer sad? Because he didn't know how to 'null' his feelings.",
    "I told my computer I needed a break. Now it won't stop sending me Kit-Kat ads.",
    "Why do Python programmers wear glasses? Because they can't C.",
    "There are only 10 types of people in the world: those who understand binary and those who don't.",
    "Why did the developer go broke? Because he used up all his cache.",
    "A computer's attention span is only as long as its power cord.",
]


@plugin(
    name="jokes",
    patterns=[
        r"\b(tell me a joke|joke please|say something funny|make me laugh)\b",
        r"\bjoke\b",
    ],
    description="Tells a programming joke.",
    priority=20,
)
def handle_joke(text: str, match) -> str:
    return random.choice(_JOKES)
