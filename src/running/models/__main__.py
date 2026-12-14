"""Run every model in order: python -m running.models"""

import sys

from running.models import endurance, fitness, forecast, load, marathon, progression, stride

STEPS = [marathon, progression, fitness, forecast, endurance, load, stride]

if __name__ == "__main__":
    for step in STEPS:
        print(f"\n{step.__name__}")
        if code := step.main():
            sys.exit(code)
