#!/usr/bin/env python3
"""Bootstrap the importable output tracker for Spack and its build workers."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from workspace_output_tracker import Outputs, tracking, record_paths, main

if __name__ == '__main__':
    sys.exit(main())
