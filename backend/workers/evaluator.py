import time

from backend.core import evaluate_one

if __name__ == "__main__":
    while True:
        try:
            if not evaluate_one():
                time.sleep(1)
        except Exception as exc:
            print("evaluation", type(exc).__name__, flush=True)
            time.sleep(2)
