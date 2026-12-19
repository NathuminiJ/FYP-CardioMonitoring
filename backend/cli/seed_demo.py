"""Local demo database seed command.

CARDIOMON_DEMO_PASSWORD='...' PYTHONPATH=. .venv/bin/python -m backend.cli.seed_demo --reset
"""

from __future__ import annotations

import argparse

from backend.app import create_app
from backend.services.demo import seed_demo


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--reset", action="store_true", help="remove existing demo rows before seeding")
    args = parser.parse_args()
    app = create_app()
    with app.app_context():
        result = seed_demo(reset=args.reset, environment=app.config.get("ENV_NAME", "development"))
    print(f"demo seed: {result['seeded']} ({result.get('reason', 'created')})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
