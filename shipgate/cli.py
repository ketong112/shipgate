"""ShipGate command line: python -m shipgate check <project_dir>.

Exit codes: 0 for SHIP, 1 for NO_SHIP, 2 for errors.
"""

import argparse
import json
import os
import sys

from shipgate.agent import run_release_check


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="shipgate",
        description="Decide SHIP or NO SHIP for a local project directory.",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    check = sub.add_parser("check", help="Check one project directory.")
    check.add_argument("project_dir", help="Path to the project to check.")
    check.add_argument(
        "--auto-approve",
        action="store_true",
        help="Approve the report write without asking. Prints a clear notice when used.",
    )
    check.add_argument("--session-id", default=None, help="Explicit session id.")
    check.add_argument(
        "--config-path",
        default=None,
        help="Path to a project local OpenMinion agents.json config file.",
    )
    check.add_argument(
        "--model",
        default=None,
        help="Model override, for example nvidia/nemotron-3.5-super-vl:free.",
    )
    check.add_argument(
        "--timeout",
        type=float,
        default=120,
        help="Per run deadline in seconds.",
    )
    return parser


def resolve_config_path(args: argparse.Namespace) -> str | None:
    if args.config_path:
        return args.config_path
    home = os.environ.get("OPENMINION_HOME")
    if home:
        candidate = os.path.join(home, ".openminion", "agents.json")
        if os.path.isfile(candidate):
            return candidate
    return None


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command != "check":
        return 2
    project_dir = os.path.abspath(args.project_dir)
    if not os.path.isdir(project_dir):
        print(f"Error: project directory not found: {project_dir}", file=sys.stderr)
        return 2
    if args.auto_approve:
        print("AUTO APPROVE ENABLED: report writes are approved without asking.")
    config_path = resolve_config_path(args)
    if config_path:
        print(f"Using OpenMinion config: {config_path}")
    else:
        print("No project local config found; using the default OpenMinion config.")
    try:
        outcome = run_release_check(
            project_dir,
            session_id=args.session_id,
            config_path=config_path,
            model=args.model,
            auto_approve=args.auto_approve,
            timeout_seconds=args.timeout,
        )
    except Exception as exc:  # noqa: BLE001 - CLI must report errors, not crash
        print(f"Error: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    verdict = outcome["verdict"]
    print(json.dumps(verdict.model_dump(), indent=2))
    print(f"Verdict: {verdict.verdict} for version {verdict.version}")
    print(verdict.summary)
    print(f"Session: {outcome['session_id']}")
    if outcome["model_verdict_used"]:
        print("Verdict source: model reply, validated as ReleaseVerdict.")
    else:
        print("Verdict source: deterministic checks from the read tools.")
    if outcome["agent_error"]:
        print(f"Agent note: {outcome['agent_error']}")
    if outcome["report_saved"]:
        print(f"Report saved: {outcome['report_path']}")
    else:
        print("Report was not saved.")
    return 0 if verdict.verdict == "SHIP" else 1


if __name__ == "__main__":
    raise SystemExit(main())
