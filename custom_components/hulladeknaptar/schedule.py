"""The collection days (no Home Assistant imports, so it is easy to test)."""
from __future__ import annotations

from collections.abc import Iterable
from datetime import date, timedelta
from typing import Any

TYPES = {
    "vegyes": "Vegyes",
    "szelektiv": "Szelektív",
    "zold": "Zöldhulladék",
    "bio": "Biohulladék",
    "fenyofa": "Fenyőfa",
    "papir": "Papír",
    "muanyag": "Műanyag",
    "uveg": "Üveg",
    "konyhai": "Konyhai hulladék",
    "lom": "Lomtalanítás",
}
STEPS = {"heti": 7, "ketheti": 14, "haromheti": 21, "negyheti": 28, "egyszer": 0}
HORIZON = timedelta(days=400)

Days = dict[str, list[str]]  # type -> ISO dates


def rule_days(rule: dict[str, Any], today: date) -> list[date]:
    """The days of a rule from a week ago until a good year ahead."""
    first = date.fromisoformat(rule["elso"])
    step = STEPS[rule["gyakorisag"]]
    if not step:
        return [first]
    start, end = today - timedelta(days=7), today + HORIZON
    if last := rule.get("utolso"):
        end = min(end, date.fromisoformat(last))
    day = first if first >= start else first + timedelta(days=-(-(start - first).days // step) * step)
    out = []
    while day <= end:
        out.append(day)
        day += timedelta(days=step)
    return out


def build(days: Days, rules: Iterable[dict[str, Any]], moves: Iterable[dict[str, Any]], today: date) -> dict[date, list[str]]:
    """Every day with the types that are collected on it, in order."""
    found: dict[date, set[str]] = {}
    for kind, dates in days.items():
        for iso in dates:
            found.setdefault(date.fromisoformat(iso), set()).add(kind)
    for rule in rules:
        for day in rule_days(rule, today):
            found.setdefault(day, set()).add(rule["tipus"])
    # taken off first and put back afterwards, so that a chain of moves does not run together
    moved = [(found.pop(date.fromisoformat(m["regi"]), set()), m.get("uj")) for m in moves]
    for kinds, new in moved:
        if new and kinds:
            found.setdefault(date.fromisoformat(new), set()).update(kinds)
    return {day: [k for k in TYPES if k in found[day]] for day in sorted(found) if found[day]}


def names(kinds: Iterable[str]) -> str:
    """``Vegyes és szelektív``"""
    words = [TYPES[k] if i == 0 else TYPES[k].lower() for i, k in enumerate(kinds)]
    return " és ".join(filter(None, (", ".join(words[:-1]), words[-1]))) if words else ""
