"""Summarise what the bot has done so far.

    python report.py            # totals + top failure causes
    python report.py --failed   # also list every failed job
    python report.py --success  # list the jobs actually submitted
"""
import json
import sys
from collections import Counter
from pathlib import Path

OUT = Path("data_folder/output")

# Job titles contain en-dashes and non-breaking hyphens that the Windows console's
# cp1252 codec cannot encode, which crashed the report mid-print.
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def load(name):
    try:
        with open(OUT / f"{name}.json", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, list) else []
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def main():
    success, failed, skipped = load("success"), load("failed"), load("skipped")
    attempted = len(success) + len(failed)

    print()
    print("=" * 62)
    print(f"  SUBMITTED successfully : {len(success)}")
    print(f"  FAILED to submit       : {len(failed)}")
    print(f"  SKIPPED (never tried)  : {len(skipped)}")
    if attempted:
        print(f"  Success rate           : {100 * len(success) / attempted:.1f}%  ({len(success)}/{attempted})")
    print("=" * 62)

    if failed:
        print("\nWHERE IT GOT STUCK (most common first):")
        for reason, n in Counter((e.get("reason") or "unknown - run predates reason logging")[:88]
                                 for e in failed).most_common(12):
            print(f"  {n:5} x  {reason}")

    if skipped:
        print("\nWHY JOBS WERE SKIPPED:")
        for reason, n in Counter((e.get("reason") or "unknown")[:88] for e in skipped).most_common(8):
            print(f"  {n:5} x  {reason}")

    if "--success" in sys.argv and success:
        print("\nAPPLICATIONS SUBMITTED:")
        for e in success:
            print(f"  {e.get('time','')}  {e.get('job_title','')[:44]:44} @ {e.get('company','')[:26]}")
            print(f"      {e.get('link','')}")

    if "--failed" in sys.argv and failed:
        print("\nEVERY FAILURE:")
        for e in failed:
            print(f"  {e.get('job_title','')[:40]:40} @ {e.get('company','')[:22]:22} -> {(e.get('reason') or '?')[:70]}")

    if not (success or failed or skipped):
        print("\nNo results yet - the bot has not recorded any jobs.")
    print()


if __name__ == "__main__":
    main()
