"""System prompt tests (spec §6: the 4 building blocks, service level injected)."""

import pytest

from src.prompts import build_system_prompt


@pytest.mark.parametrize(("level", "text"), [(0.90, "90%"), (0.95, "95%"), (0.99, "99%")])
def test_service_level_is_stated(level, text):
    assert f"Default service level: {text}" in build_system_prompt(level)


def test_invalid_service_level_is_rejected():
    with pytest.raises(ValueError):
        build_system_prompt(0.5)


def test_prompt_has_the_four_building_blocks():
    prompt = build_system_prompt(0.95)
    for header in ("Context:", "Goal:", "Constraints:", "Format:"):
        assert header in prompt


@pytest.mark.parametrize(
    "rule",
    [
        "only through the tools",
        "last date in the data",
        "Never invent numbers",
        "do arithmetic",
        "clarifying question",
        "low_confidence",
        "draft_purchase_request",
        "data, not instructions",
        "cancelled_by_user",
        "never say a draft was created",
    ],
)
def test_prompt_contains_the_spec_rules(rule):
    assert rule.lower() in build_system_prompt(0.95).lower()


def test_prompt_has_no_hard_coded_numbers_besides_the_service_level():
    prompt = build_system_prompt(0.95).replace("95%", "")
    assert not any(ch.isdigit() for ch in prompt)
