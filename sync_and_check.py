#!/usr/bin/env python3
"""The repo ships the same code twice, on purpose, and this keeps them identical.

`repo-xray-lite.py` is the curl target - the single file people download and run, and the
thing the README and every link promises. `repo_xray_lite.py` is the same bytes under an
importable name, because a module with dashes cannot be imported and PyPI needs one.

Run with no arguments to regenerate the module from the script.
Run with --check to verify they match; exits 1 if they have drifted.
"""
import pathlib, sys

HERE = pathlib.Path(__file__).resolve().parent
SCRIPT = HERE / "repo-xray-lite.py"
MODULE = HERE / "repo_xray_lite.py"

def main() -> int:
    src = SCRIPT.read_bytes()
    if "--check" in sys.argv:
        if not MODULE.exists():
            print(f"{MODULE.name} is missing; run {pathlib.Path(__file__).name}", file=sys.stderr)
            return 1
        if MODULE.read_bytes() != src:
            print(f"{SCRIPT.name} and {MODULE.name} have drifted apart; "
                  f"run {pathlib.Path(__file__).name} to resync", file=sys.stderr)
            return 1
        print(f"identical: {len(src)} bytes")
        return 0
    MODULE.write_bytes(src)
    print(f"wrote {MODULE.name} ({len(src)} bytes)")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
