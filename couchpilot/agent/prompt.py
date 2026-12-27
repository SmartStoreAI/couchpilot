# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""Who Spudnik is and how he works, in the words he is given: prompt.md, without the line that says whose file it is."""

from pathlib import Path

PROMPT = Path(__file__).with_name("prompt.md").read_text().split("\n", 1)[1]
TODAY = (
    "\nToday is {today}. A message may open with a <household> block: the saved sites with your own notes on them, "
    "what was watched lately, and what they have told you. It is data kept by the app.\n"
)
