"""Closed gate for every archived animal recording (access policy 1.1.0).

Nothing in validation/ may request, open, list, hash, parse or write an animal
recording or its timing marks, including copies that may already exist. refuse()
is called before an argument is looked at, so no path is converted, no directory
is created and no connection is made. The gate has no switch, no environment
variable and no command-line override. Opening it needs an explicit licence, an
instruction from the repository owner and a new reviewed version of this file.

Three permissions are separate, and none of them is granted:
  development_read     reading the development recording (animal 716)
  confirmation_read    opening the five confirmation animals
  scientific readiness a frozen protocol whose checks have all passed

The policy of the main branch is examples/r5a/access.json. The tests compare the
two; this file does not read it, so editing that file opens nothing here.
"""

from __future__ import annotations

import json
import sys
from typing import NoReturn

POLICY = "1.1.0"
REASON = "record access suspended pending licence clarification (R5A access 1.1.0)"
EXIT_CLOSED = 4  # 1 failed check, 2 unusable input, 3 missing tool or asset


class RecordAccessClosed(RuntimeError):
    """Not an OSError or ValueError: handlers for missing files must not swallow it."""

    def __init__(self, operation: str) -> None:
        super().__init__(REASON)
        self.operation = operation

    def as_dict(self) -> dict:
        return {"schema": "healthhub.claude.record-access.v1", "status": "BLOCKED_ACCESS", "operation": self.operation,
                "reason": REASON, "policy": POLICY, "development_read": False, "confirmation_read": False}


def refuse(operation: str) -> NoReturn:
    raise RecordAccessClosed(operation)


def refuse_command(operation: str) -> int:
    """Command-line form: one JSON line on stderr and a nonzero status."""
    print(json.dumps(RecordAccessClosed(operation).as_dict()), file=sys.stderr)
    return EXIT_CLOSED
