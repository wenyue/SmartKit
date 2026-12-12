"""Run the shared web CLI with the copilot session's preview policy."""
from pathlib import Path
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from local_web.cli import main
    from project_state.models import Harness

    raise SystemExit(main(harness=Harness.COPILOT))
