"""Entry point for ``python -m tankdesigner`` and for PyInstaller.

Keeping a dedicated module makes the frozen Windows executable start in
the same code path as the installed console script.
"""

from tankdesigner.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
