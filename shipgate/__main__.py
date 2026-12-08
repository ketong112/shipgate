"""Allow python -m shipgate to run the command line."""

from shipgate.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
