# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""What every route has at hand."""

from dataclasses import dataclass, field

from ..couch import Couch
from .doors import Doors
from .link import Link


@dataclass
class App:
    link: Link
    couch: Couch
    doors: Doors = field(default_factory=Doors)
