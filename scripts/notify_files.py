"""Send each notices/*.txt added since $BEFORE to Telegram. Exits 1 if one was not delivered."""
import os, subprocess, sys
from pathlib import Path
from notify import send

out = subprocess.run(["git", "diff", "--name-only", "--diff-filter=A", os.environ["BEFORE"], "HEAD", "--", "notices/"],
                     check=True, capture_output=True, text=True).stdout.split()
bad = 0
for name in sorted(n for n in out if n.endswith(".txt")):
    problem = send(Path(name).read_text().strip()[:3500])
    print(name, problem or "sent"); bad += bool(problem)
sys.exit(1 if bad else 0)
