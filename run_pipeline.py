#!/usr/bin/env python3
"""
Quick start script for Massachusetts Bid Data Collection.

Run this to collect Phase 1 data (no accounts required):
    python run_pipeline.py

To run with options:
    python run_pipeline.py --limit 100 --evaluate
"""

import sys
from pathlib import Path

# Add src to path
src_path = Path(__file__).parent
sys.path.insert(0, str(src_path))

from src.pipeline import main

if __name__ == "__main__":
    main()
