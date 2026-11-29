"""Command line: python -m src.history {profile}"""
import sys


def main() -> None:
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "profile":
        from . import profile
        print("Profile:", profile.run())
    else:
        sys.exit("Usage: python -m src.history {profile}")


if __name__ == "__main__":
    main()
