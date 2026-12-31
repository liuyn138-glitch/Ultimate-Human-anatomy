"""Collect a portable unittest inventory, including all skips. Works under -S."""
import json
from pathlib import Path
import sys
import unittest


class Record(unittest.TextTestResult):
    def startTest(self, test):
        self.ids.append(test.id())
        super().startTest(test)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.ids = []


def main():
    suite = unittest.defaultTestLoader.discover("tests")
    result = unittest.TextTestRunner(verbosity=2, resultclass=Record).run(suite)
    broken = [test.id() for test, _ in result.failures+result.errors+result.expectedFailures]
    broken.extend(test.id() for test in result.unexpectedSuccesses)
    skipped = {test.id(): reason for test, reason in result.skipped}
    passed = result.testsRun-len(broken)-len(skipped)
    success = (result.wasSuccessful() and not broken and passed > 0 and
               len(set(result.ids)) == result.testsRun)
    report = dict(count=result.testsRun, ids=result.ids, skipped=skipped, failed=broken,
                  passed=passed, no_site=bool(sys.flags.no_site), success=success)
    with Path(sys.argv[1]).open("x", encoding="utf-8", newline="\n") as f:
        json.dump(report, f, ensure_ascii=False, sort_keys=True, indent=2)
        f.write("\n")
    return 0 if success else 1


if __name__ == "__main__":
    raise SystemExit(main())
