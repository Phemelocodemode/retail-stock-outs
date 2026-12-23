"""Run everything: python run.py"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STEPS = ["generate", "clean", "estimate", "compare", "build_planner", "check_results"]

if __name__ == "__main__":
    for step in STEPS:
        subprocess.run([sys.executable, "-X", "utf8", f"pipeline/{step}.py"], cwd=ROOT, check=True)
