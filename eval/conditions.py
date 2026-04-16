"""
Condition definitions for the RTK vs Caveman evaluation.

Each condition specifies:
- system_prompt: injected as system message (None = no system prompt)
- process_fixture: whether to simulate RTK compression on the tool output
- rtk_mode: 'standard' or 'ultra' (only relevant if process_fixture=True)
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

CAVEMAN_SKILL_PATH = Path(__file__).parent.parent / "caveman" / "skills" / "caveman" / "SKILL.md"


def _load_caveman_skill() -> str:
    return CAVEMAN_SKILL_PATH.read_text(encoding="utf-8")


def _caveman_system(level: str) -> str:
    """Build Caveman system prompt filtered to a specific intensity level."""
    skill_text = _load_caveman_skill()
    # Prepend terse instruction (matches Caveman's own eval methodology)
    return f"Answer concisely.\n\n{skill_text}\n\nUse intensity level: {level}."


TERSE_PROMPT = "Answer concisely."


@dataclass
class Condition:
    id: str
    name: str
    system_prompt: str | None
    process_fixture: bool  # simulate RTK compression on tool output
    rtk_mode: str | None  # 'standard' or 'ultra'
    description: str

    def short_label(self) -> str:
        return self.id


# All experimental conditions
CONDITIONS: list[Condition] = [
    Condition(
        id="C0",
        name="control",
        system_prompt=None,
        process_fixture=False,
        rtk_mode=None,
        description="No optimization. Baseline.",
    ),
    Condition(
        id="C1",
        name="terse_only",
        system_prompt=TERSE_PROMPT,
        process_fixture=False,
        rtk_mode=None,
        description="System prompt: 'Answer concisely.' Generic terseness control.",
    ),
    Condition(
        id="C2",
        name="rtk_standard",
        system_prompt=None,
        process_fixture=True,
        rtk_mode="standard",
        description="RTK installed, default settings. Compresses tool output.",
    ),
    Condition(
        id="C3",
        name="rtk_ultra",
        system_prompt=None,
        process_fixture=True,
        rtk_mode="ultra",
        description="RTK installed, --ultra-compact. Maximum tool output compression.",
    ),
    Condition(
        id="C4",
        name="caveman_lite",
        system_prompt=_caveman_system("lite"),
        process_fixture=False,
        rtk_mode=None,
        description="Caveman speaking mode: lite. No filler, keep articles.",
    ),
    Condition(
        id="C5",
        name="caveman_full",
        system_prompt=_caveman_system("full"),
        process_fixture=False,
        rtk_mode=None,
        description="Caveman speaking mode: full (default). Drop articles, fragments OK.",
    ),
    Condition(
        id="C6",
        name="caveman_ultra",
        system_prompt=_caveman_system("ultra"),
        process_fixture=False,
        rtk_mode=None,
        description="Caveman speaking mode: ultra. Maximum response compression.",
    ),
    Condition(
        id="C7",
        name="rtk_caveman_full",
        system_prompt=_caveman_system("full"),
        process_fixture=True,
        rtk_mode="standard",
        description="Combined: RTK standard + Caveman full.",
    ),
    Condition(
        id="C8",
        name="rtk_ultra_caveman_ultra",
        system_prompt=_caveman_system("ultra"),
        process_fixture=True,
        rtk_mode="ultra",
        description="Combined: RTK ultra + Caveman ultra. Maximum compression both.",
    ),
]

CONDITIONS_BY_ID = {c.id: c for c in CONDITIONS}
