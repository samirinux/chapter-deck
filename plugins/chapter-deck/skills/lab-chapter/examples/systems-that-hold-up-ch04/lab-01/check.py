"""Compare your prediction with what hit_ratio.py prints.

It will not run until prediction.txt holds a number, so it never shows the answer first.
"""

import re
import subprocess
import sys
from pathlib import Path


def number(text):
    found = re.search(r"\d+(?:\.\d+)?", text)
    return float(found.group()) if found else None


guess_text = Path("prediction.txt").read_text(encoding="utf-8").strip()
if not guess_text:
    sys.exit("Write your prediction in prediction.txt first, then run this check again.")
guess = number(guess_text)
if guess is None:
    sys.exit("prediction.txt should hold a number, for example 40%.")

result = subprocess.run([sys.executable, "hit_ratio.py"], capture_output=True, text=True, timeout=30)
actual = number(result.stdout)
if guess != actual:
    sys.exit(f"Not yet. The code printed: {result.stdout.strip()}\n"
             "Find the request that you counted wrongly, then write a new prediction.")
print("Your prediction matches what the code prints.")
