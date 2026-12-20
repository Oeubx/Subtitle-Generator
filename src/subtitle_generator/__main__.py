"""Allow running the desktop app via `python -m subtitle_generator`."""

from subtitle_generator.app import main

if __name__ == "__main__":
    raise SystemExit(main())
