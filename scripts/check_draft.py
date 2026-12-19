"""Check Gnani drafting with synthetic experience only. No database writes."""

import argparse
import sys

from dotenv import load_dotenv
from fastapi import HTTPException

from backend.drafting import DraftRequest, generate
from backend.paths import ROOT


def main():
    load_dotenv(ROOT / ".env")
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--minutes", type=int, default=6, choices=range(3, 121), metavar="3-120"
    )
    request = DraftRequest(
        duration_minutes=parser.parse_args().minutes,
        role="Product Designer",
        resume=(
            "Designed an onboarding flow for a mobile banking app. "
            "Built a Figma prototype and ran moderated usability tests. "
            "Compared completion rates and worked with engineers to improve accessibility."
        ),
    )
    try:
        result = generate(request)
    except HTTPException as exc:
        print(exc.detail, file=sys.stderr)
        return 1
    print(
        "Synthetic draft for",
        result["role"],
        result["duration_minutes"],
        "minutes,",
        result["total"],
        "questions",
    )
    for i, question in enumerate(result["questions"], 1):
        print(
            i,
            question["criterion"],
            "·",
            question["ask"],
            len(question["probes"]),
            "follow-ups",
        )
    print(
        "Draft validated. Check how closely the questions match the supplied experience."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
