#!/bin/bash
set -eu
cd "$(dirname "$0")"
if [[ "$(uname -s)" != Darwin ]]; then
  echo "Use this launcher on macOS. See README.md for other systems." >&2
  exit 1
fi
runtime=.venv/mac/bin/python
if [[ "$#" -gt 0 && "$1" == --install ]]; then
  shift
  if [[ ! -x "$runtime" ]]; then
    python3 -c 'import sys; assert sys.version_info >= (3,11), "Install Python 3.11 or later."'
    python3 -m venv .venv/mac
  fi
  "$runtime" -m pip install --only-binary=:all: 'pyobjc-framework-Cocoa>=10.3,<13'
fi
if [[ ! -x "$runtime" ]]; then
  echo "First run: bash Start-Mac.command --install --check" >&2
  exit 1
fi
"$runtime" -I -c 'import AppKit; from PyObjCTools import AppHelper' || {
  echo "Cocoa runtime missing. Run bash Start-Mac.command --install --check" >&2
  exit 1
}
exec "$runtime" setup_freefall.py "$@"
