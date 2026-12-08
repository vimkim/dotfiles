"""Command routing and feature orchestration."""

import argparse
import sys
from pathlib import Path

from . import dotfiles, github, profiles, projects, skills, tools
from .common import Failed, Results
from .state import State


def parser():
    cli = argparse.ArgumentParser(
        description="Daily dotfiles, tool and skill upkeep (Python 3.11+)."
    )
    cli.add_argument(
        "--config",
        type=Path,
        default=projects.default_config(),
        help="personal-project TOML file",
    )
    mode = cli.add_mutually_exclusive_group()
    for flag, help_text in (
        ("run", "run all upkeep and stamp today (default)"),
        ("dotfiles-only", "fetch, fast-forward and apply dotfiles without stamping today"),
        ("remind", "print pending upkeep, or stay silent if run today"),
        ("status", "show cached versions and today's run state"),
        ("stale", "list lock-backed stale third-party skills"),
        ("prune", "move stale third-party skills into recoverable trash"),
        ("reset", "clear today's stamp"),
    ):
        mode.add_argument(f"--{flag}", action="store_true", help=help_text)
    cli.add_argument(
        "--install-missing",
        action="store_true",
        help="clone missing inventory projects on main and run their recipe instead of skipping",
    )
    group = cli.add_argument_group(
        "profiles",
        "Inventory entries with a profile run only when that profile is enabled. "
        "This machine's choice lives in daily-update-profiles.toml next to the "
        "inventory (chezmoi data profiles.NAME); without it, profiles stay disabled.",
    )
    for flag, help_text in (
        ("with", "also upkeep profile NAME for this run (repeatable)"),
        ("without", "skip profile NAME for this run (repeatable)"),
        ("only", "refresh dotfiles and upkeep only profile NAME; no tool "
                 "upgrades, skill maintenance or stamp (repeatable)"),
    ):
        group.add_argument(
            f"--{flag}", dest=f"{flag}_profiles", action="append", default=[],
            metavar="NAME", help=help_text,
        )
    return cli


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv == ["help"]:
        argv = ["--help"]
    cli = parser()
    args = cli.parse_args(argv)
    chosen = args.with_profiles, args.without_profiles, args.only_profiles
    if any(chosen) and (
        args.dotfiles_only or args.remind or args.status or args.stale or args.prune or args.reset
    ):
        cli.error("--with, --without and --only apply only to a normal run")
    if args.install_missing and (
        args.dotfiles_only or args.remind or args.status or args.stale or args.prune or args.reset
    ):
        cli.error("--install-missing applies only to a normal run")
    try:
        profiles.check_flags(*chosen)
    except profiles.UsageError as error:
        cli.error(str(error))
    state = State()
    try:
        if args.remind:
            if state.pending():
                state.status()
            return 0
        if args.status:
            state.status()
            return 0
        if args.reset:
            state.stamp.unlink(missing_ok=True)
            print(
                "daily-update: stamp cleared; the reminder returns on the next shell."
            )
            return 0
        if args.dotfiles_only:
            results = Results()
            results.run("dotfiles", dotfiles.update)
            return results.summary()
        # Validate the full inventory before any update or prune can mutate state.
        try:
            configured = projects.load_projects(args.config.expanduser())
        except (OSError, ValueError) as error:
            raise Failed(f"invalid project config {args.config}: {error}") from error
        if args.stale:
            rows = skills.stale(configured)
            state.cache_stale(rows)
            skills.report(rows)
            return 0
        if args.prune:
            skills.prune(configured, state)
            return 0
        try:
            machine = profiles.load(profiles.default_file())
        except (OSError, ValueError) as error:
            raise Failed(
                f"invalid profiles file {profiles.default_file()}: {error}"
            ) from error
        try:
            active, warnings = profiles.resolve(configured, machine, *chosen)
        except profiles.UsageError as error:
            cli.error(str(error))
        for line in warnings + profiles.hints(configured, machine, sum(chosen, [])):
            print(line, file=sys.stderr)
        if args.only_profiles:
            results = Results()
            results.run("dotfiles", dotfiles.update)
            projects.run_projects(
                configured, results, active, only=True, install_missing=args.install_missing
            )
            return results.summary()
        results = Results()
        results.run("dotfiles", dotfiles.update)
        results.run("gh", github.cli)
        results.run("gh-stack", github.stack)
        for agent in ("codex", "claude-code"):
            results.run(f"gh-stack skill:{agent}", lambda agent=agent: github.skill(agent))
        results.run("codex", tools.codex)
        results.run("claude", lambda: tools.upgrade("claude", "update"))
        projects.run_projects(configured, results, active, install_missing=args.install_missing)
        results.run("skills", lambda: skills.update(configured))

        def scan():
            rows = skills.stale(configured)
            state.cache_stale(rows)
            skills.report(rows)

        results.run("stale scan", scan)
        state.mark()
        code = results.summary()
        print(f"stamped {state.today}; the startup reminder is silent until tomorrow.")
        return code
    except (Failed, OSError) as error:
        print(f"daily-update: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\ndaily-update: interrupted", file=sys.stderr)
        return 130
