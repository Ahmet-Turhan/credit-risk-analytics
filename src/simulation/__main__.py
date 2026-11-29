"""Command line: python -m src.simulation {profile|build}"""
import sys

from . import profile


def main() -> None:
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "profile":
        print("Profile:", profile.run())
    elif cmd == "build":
        from . import build_months
        build_months.main()
    else:
        sys.exit("Usage: python -m src.simulation {profile|build}")


if __name__ == "__main__":
    main()
