"""Machine profiles: opt-in groups of inventory projects for upkeep."""

import re
import tomllib
from pathlib import Path

from .projects import PROFILE_NAME, default_config


class UsageError(Exception):
    """A profile selection that must be rejected before any state changes."""


def default_file():
    return default_config().with_name("daily-update-profiles.toml")


def load(path):
    """Return the enabled names, or None when this machine has not decided."""
    try:
        stream = path.open("rb")
    except FileNotFoundError:
        return None
    with stream:
        data = tomllib.load(stream)
    names = data.get("profiles")
    if set(data) != {"profiles"} or not isinstance(names, list) or not all(
        isinstance(name, str) and re.fullmatch(PROFILE_NAME, name) for name in names
    ):
        raise ValueError("expected profiles = [NAME, ...]")
    return set(names)


def check_flags(with_, without, only):
    """Reject contradictory flags; needs no inventory."""
    if only and (with_ or without):
        raise UsageError("--only cannot be combined with --with or --without")
    both = sorted(set(with_) & set(without))
    if both:
        raise UsageError(f"profile in both --with and --without: {', '.join(both)}")


def resolve(projects, machine, with_, without, only):
    """Return (active profile names, warnings) for this run.

    Precedence: --only, then --with/--without over the machine file.
    Undetermined (None) and disabled profiles run no upkeep.
    """
    declared = {project.profile for project in projects if project.profile}
    unknown = sorted((set(with_) | set(without) | set(only)) - declared)
    if unknown:
        known = ", ".join(sorted(declared)) or "none"
        raise UsageError(f"unknown profile: {', '.join(unknown)} (declared: {known})")
    warnings = [
        f"daily-update: ignoring profile {name!r} enabled on this machine but absent from the inventory"
        for name in sorted((machine or set()) - declared)
    ]
    if only:
        return set(only), warnings
    return ((machine or set()) & declared | set(with_)) - set(without), warnings


def hints(projects, machine, mentioned):
    """One line per undetermined profile whose upkept checkout exists."""
    if machine is not None:
        return []
    lines = []
    for name in sorted({p.profile for p in projects if p.profile} - set(mentioned)):
        present = [p.path for p in projects if p.profile == name and p.update and p.path.exists()]
        if present:
            lines.append(
                f"daily-update: profile {name!r} is undetermined, so {display(present[0])} "
                f"is not upkept; decide with chezmoi init --promptBool "
                f"'Enable the {name} profile=true' (or =false), or run once with --with {name}"
            )
    return lines


def display(path):
    try:
        return "~/" + str(path.relative_to(Path.home()))
    except ValueError:
        return str(path)
