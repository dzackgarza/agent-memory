from __future__ import annotations

import sys

from agent_memory.compatibility import (
    HelpInvocation,
    LegacyInvocation,
    MissingCapability,
    MalformedStaticRequest,
    OperationalInvocation,
    VersionInvocation,
    classify_invocation,
    missing_capability_diagnostic,
)


def main() -> None:
    invocation = classify_invocation(sys.argv[1:])
    if isinstance(invocation, HelpInvocation):
        from agent_memory.cli import build_cli

        build_cli()(sys.argv[1:], print_error=False, exit_on_error=False)
        return
    if isinstance(invocation, VersionInvocation):
        from agent_memory.compatibility import MANIFEST

        print(MANIFEST.render_json())
        return
    if isinstance(invocation, MissingCapability):
        print(missing_capability_diagnostic(invocation.capability), file=sys.stderr)
        raise SystemExit(1)
    if isinstance(invocation, (LegacyInvocation, MalformedStaticRequest)):
        print(f"Error: {invocation.diagnostic}", file=sys.stderr)
        raise SystemExit(1)
    assert isinstance(invocation, OperationalInvocation), f"unknown invocation: {invocation}"
    from agent_memory.cli import main as operational_main

    operational_main(invocation.arguments)


if __name__ == "__main__":
    main()
