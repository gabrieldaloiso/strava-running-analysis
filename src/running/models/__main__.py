"""Run every model in order: python -m running.models"""

import sys

from running.models import fitness, forecast, marathon, progression

STEPS = [marathon, progression, fitness, forecast]

if __name__ == "__main__":
    for step in STEPS:
        print(f"\n{step.__name__}")
        if code := step.main():
            sys.exit(code)
