"""Command line: python -m src.history {profile | load [table ...] | features [set ...]}"""
import os
import sys


def main() -> None:
    cmd, args = (sys.argv[1], sys.argv[2:]) if len(sys.argv) > 1 else ("", [])
    if cmd == "profile":
        from . import profile
        print("Profile:", profile.run())
    elif cmd == "load":
        from . import load
        results = load.run(args or None, triggered_by=os.environ.get("CRA_TRIGGER", "manual"))
        for r in results:
            print(f"{r.table:<16} {r.status:<8} {r.counts} {r.error or ''}")
        sys.exit(0 if all(r.status == "SUCCESS" for r in results) else 1)
    elif cmd == "features":
        from . import features
        results = features.run(args or None, triggered_by=os.environ.get("CRA_TRIGGER", "manual"))
        for r in results:
            print(f"{r.feature_set:<16} {r.status:<8} {r.counts} {r.error or ''}")
        sys.exit(0 if all(r.status == "SUCCESS" for r in results) else 1)
    else:
        sys.exit("Usage: python -m src.history {profile | load [table ...] | features [set ...]}")


if __name__ == "__main__":
    main()
