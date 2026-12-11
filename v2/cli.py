"""Developer-only diagnostic entrypoint. No recipient-facing CLI in final release."""
import argparse
import json
from pathlib import Path

from .portable import DriveError, DriveLayout, prepare_drive, preflight, target_for


def main():
    parser = argparse.ArgumentParser(description="Streaming Platform v2 storage preflight")
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--prepare", action="store_true")
    parser.add_argument("--allow-nonempty", action="store_true")
    args = parser.parse_args()
    try:
        layout = (prepare_drive(args.root, allow_nonempty=args.allow_nonempty)
                  if args.prepare else DriveLayout(args.root.resolve()))
        report = preflight(layout, target_for())
        print(json.dumps(report, indent=2))
        return 2 if report["warnings"] else 0
    except DriveError as exc:
        parser.exit(1, "Preflight failed: %s\n" % exc)


if __name__ == "__main__":
    raise SystemExit(main())
