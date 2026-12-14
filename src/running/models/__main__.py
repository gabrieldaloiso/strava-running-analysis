"""Run every model in order: python -m running.models"""

import sys

from running.models import marathon, progression

STEPS = [marathon, progression]

if __name__ == "__main__":
    for step in STEPS:
        print(f"\n{step.__name__}")
        if code := step.main():
            sys.exit(code)
