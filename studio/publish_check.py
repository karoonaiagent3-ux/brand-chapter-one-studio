"""Private test of the direct YouTube/Facebook connection (no Make). See studio.make_check."""
import sys

from .make_check import run
from .publisher import DirectPlatform

if __name__ == "__main__":
    sys.exit(run(DirectPlatform, "direct_ready.json"))
