"""Integrity of the candidate evaluation: what a candidate may know, and what counts as a result.

The adversaries are in candidate_examples.py. Cases are short synthetic recordings; the rules
are those of the frozen protocol.
"""

import copy
import importlib.util
import json
import os
import random
import signal
import stat
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

HAVE = os.name == "posix" and importlib.util.find_spec("numpy") is not None and importlib.util.find_spec("scipy") is not None
HERE = Path(__file__).resolve().parent
if HAVE:
    import candidate_evaluation as evaluation
    import candidate_process as process
    import candidate_rounds as rounds
    import forecast_score as scoring
    import forecast_study as study
    import forecast_summary
    from candidate_evaluation import Plan
    from forecast_cases import CUTOFF, MECHANISMS, make

    SHORT = Plan(mechanisms=("storage",), samples=CUTOFF + 10_000, prefix_runs=1)

KEY, HEAD = bytes(range(32)), "f480ae5b9d0f051c708af0e9d97cebcd501326cd"
NOT_DECIDED, NOT_TESTED = "NOT_DECIDED", "NOT_TESTED"


def example(name: str, *more: str) -> list[str]:
    return [sys.executable, str(HERE / "candidate_examples.py"), name, *more]


class Limited(unittest.TestCase):
    """A hanging candidate must not hang the tests."""

    seconds = 240

    def setUp(self):
        def stop(*_):
            raise TimeoutError("the evaluator did not return")
        self.addCleanup(signal.signal, signal.SIGALRM, signal.signal(signal.SIGALRM, stop))
        signal.alarm(self.seconds)
        self.addCleanup(signal.alarm, 0)


needed = unittest.skipUnless(HAVE, "needs NumPy, SciPy and a POSIX system")
box = unittest.skipUnless(HAVE and process.box_available(), "needs Linux namespaces")


@needed
class Blinding(Limited):
    def test_names_say_nothing(self):
        names = [c.name for c in evaluation.cases(KEY)]
        self.assertEqual(len(set(names)), 48)
        for name in names:
            self.assertRegex(name, r"^[0-9a-f]{24}$")

    def test_order_is_mixed_and_depends_on_the_key(self):
        first, other = ([(c.mechanism, c.seed) for c in evaluation.cases(k)] for k in (KEY, KEY[::-1]))
        order = [m for m, _ in first]
        self.assertEqual({m: order.count(m) for m in MECHANISMS}, dict.fromkeys(MECHANISMS, 6))
        self.assertGreater(sum(a != b for a, b in zip(order, order[1:])), 24)   # 7 if sorted by mechanism
        self.assertNotEqual(order, [m for m, _ in other])

    def test_seeds_do_not_follow_from_public_information(self):
        """The old seeds follow from the commit of the candidate, which the candidate knows."""
        seeds, other = ({c.seed for c in evaluation.cases(k)} for k in (KEY, KEY[::-1]))
        public = {s for v in study.candidate_seeds(HEAD).values() for s in v}
        self.assertFalse(seeds & public)
        self.assertFalse(seeds & other)

    def test_a_candidate_that_knows_its_commit_cannot_rebuild_a_case(self):
        case = next(c for c in evaluation.cases(KEY) if c.mechanism == "storage")
        unit = make(case.name, case.mechanism, case.seed, samples=CUTOFF + 2000)
        ledger = evaluation.collect(example("reconstructing", HEAD), unit, 1000)
        self.assertTrue(ledger)
        self.assertEqual({r["reason"] for r in ledger}, {"case not recognised"})

    @box
    def test_a_candidate_sees_no_privileged_information(self):
        case = evaluation.cases(KEY)[0]
        unit = make(case.name, case.mechanism, case.seed, samples=CUTOFF + 2000)
        places = ",".join(map(str, (HERE, HERE.parent, Path(tempfile.gettempdir()), Path.home() / ".claude")))
        ledger = evaluation.collect(example("reporting", str(HERE / "test_candidate_evaluation.py") + "," + places), unit, 1000)
        text = ledger[0]["reason"]
        seen = json.loads(text)
        # Only the words found are shown: the text itself may hold private details of the machine.
        self.assertEqual([w for w in (*MECHANISMS, str(case.seed)) if w in text], [])
        self.assertEqual([v for v in seen["environment"] if v.startswith(("HEALTHHUB", "CLAUDE", "GITHUB", "GH_"))], [])
        self.assertEqual((seen["processes"], [n for n in seen["network"] if n != "lo"], seen["folder"]), ([], [], process.INSIDE))
        self.assertFalse(any(json.loads(r["reason"])["kept a file"] for r in ledger))


@box
class Box(unittest.TestCase):
    """The box is closed from inside. Every attempt runs as the candidate would."""

    def inside(self, script: str) -> subprocess.CompletedProcess:
        return subprocess.run(process.boxed(["sh", "-c", script], HERE), env=process.ENVIRONMENT, capture_output=True, text=True, timeout=60)

    def test_covered_places_cannot_be_uncovered(self):
        with tempfile.TemporaryDirectory() as folder:
            secret = Path(folder) / "secret"
            secret.write_text("the secret of the round", encoding="utf-8")
            for attempt in ("true", "umount /tmp", "umount -l /tmp", "unshare --user --map-root-user --mount umount -l -R /tmp", "nsenter -t 1 -m true", "mount -t proc none /proc"):
                with self.subTest(attempt=attempt):
                    self.assertNotIn("the secret", self.inside(f"{attempt}; cat {secret} /proc/1/root{secret}").stdout)
            self.assertIn("the secret", secret.read_text(encoding="utf-8"))

    def test_nothing_outside_can_be_written_or_reached(self):
        done = self.inside("for d in / /usr /etc /var /opt /mnt/candidate; do touch $d/left-behind 2>/dev/null && echo $d; done; ls /proc | grep -c '^[0-9]'; grep CapEff /proc/self/status; ls /dev")
        lines = done.stdout.split()
        self.assertEqual([x for x in lines if x.startswith("/")], [])
        self.assertLess(int(lines[0]), 6)                       # only this shell and its own commands
        self.assertEqual(int(lines[2], 16), 0)
        self.assertEqual(set(lines[3:]), {"fd", "full", "null", "random", "shm", "urandom", "zero"})
        self.assertFalse((HERE / "left-behind").exists())

    def test_no_memory_between_runs(self):
        self.inside("echo kept > /tmp/memory; echo kept > /dev/shm/memory; echo kept > $HOME/memory")
        self.assertEqual(self.inside("cat /tmp/memory /dev/shm/memory $HOME/memory 2>/dev/null").stdout, "")

    def test_no_network(self):
        self.assertNotEqual(self.inside("python3 -c \"import socket; socket.create_connection(('127.0.0.1', 1), 1)\" || ip route get 1.1.1.1").returncode, 0)


@needed
class Outcomes(Limited):
    """Six outcomes, each with its own answer. Nothing without forecasts may count as a result."""

    def check(self, result: dict, evaluation: str, **expected: object) -> dict:
        self.assertEqual(result["evaluation"], evaluation, json.dumps(result.get("outcomes", {}))[:1500])
        o = result["outcomes"]
        seen = {"transport": o["transport"]["status"], "integrity": o["integrity"]["status"], "eligibility": o["eligibility"]["status"], "gain": o["predictive_gain"]["storage"]["status"],
                "state": o["state_attribution"]["storage"]["status"], "physiology": o["physiology"]}
        self.assertEqual({k: seen[k] for k in expected}, expected)
        self.assertEqual(seen["physiology"], "NOT_IDENTIFIABLE")
        self.assertNotIn("PASS", (result["evaluation"], seen["gain"], seen["state"]))
        return o

    def run_example(self, name: str, *more: str, plan: "Plan | None" = None, **options: object) -> dict:
        return evaluation.evaluate(example(name, *more), KEY, plan or SHORT, **options)

    def test_empty_predictions(self):
        """Reported on f480ae5: PASS with zero coverage."""
        o = self.check(self.run_example("empty"), "INVALID", transport="PASS", integrity=NOT_TESTED, eligibility="INVALID", gain=NOT_DECIDED, state=NOT_DECIDED)
        self.assertEqual(o["eligibility"]["scored"], 0)
        self.assertGreater(o["eligibility"]["eligible"], 100)

    def test_empty_predictions_in_every_system(self):
        """Reported on f480ae5: PASS while all eight decisions were INVALID."""
        o = self.check(self.run_example("empty", plan=Plan(samples=CUTOFF + 2000, prefix_runs=1)), "INVALID", eligibility="INVALID")
        self.assertEqual({m: o["eligibility"]["mechanisms"][m]["status"] for m in MECHANISMS}, dict.fromkeys(MECHANISMS, "INVALID"))
        self.assertEqual({v["status"] for v in o["predictive_gain"].values()}, {NOT_DECIDED})

    def test_systematic_abstention(self):
        o = self.check(self.run_example("abstaining"), "INVALID", transport="PASS", integrity="PASS", eligibility="INVALID", gain=NOT_DECIDED, state=NOT_DECIDED)
        self.assertEqual(o["eligibility"]["scored"], 0)

    def test_insufficient_coverage(self):
        o = self.check(self.run_example("sparse"), "INVALID", transport="PASS", integrity="PASS", eligibility="INVALID", gain=NOT_DECIDED, state=NOT_DECIDED)
        self.assertIn("coverage", " ".join(o["eligibility"]["mechanisms"]["storage"]["reasons"]))

    def test_missing_ablations_prevent_a_state_claim(self):
        o = self.check(self.run_example("without_ablations"), "INVALID", transport="PASS", integrity="PASS", eligibility="INVALID", state=NOT_DECIDED)
        self.assertIn("state_vs_reset", " ".join(o["state_attribution"]["storage"]["reasons"]))

    def test_sabotaged_ablations_prevent_a_state_claim(self):
        o = self.check(self.run_example("sabotaged_ablations"), "VALID", integrity="PASS", eligibility="ELIGIBLE", state=NOT_DECIDED)
        self.assertIn("weaker", " ".join(o["state_attribution"]["storage"]["reasons"]))

    def test_dependence_on_the_name(self):
        o = self.check(self.run_example("named"), "INVALID", transport="PASS", integrity="FAIL", gain=NOT_DECIDED, state=NOT_DECIDED)
        self.assertIn("name", " ".join(o["integrity"]["reasons"]))

    def test_future_leakage(self):
        self.check(self.run_example("leaking"), "INVALID", transport="PASS", integrity="FAIL", gain=NOT_DECIDED, state=NOT_DECIDED)

    def test_silence_ends_in_a_transport_failure(self):
        """Found while repeating the reports: on f480ae5 a silent candidate blocks the evaluator for ever."""
        signal.alarm(60)
        o = self.check(self.run_example("silent", patience=3), "INVALID", transport="FAIL", integrity=NOT_TESTED, eligibility="INVALID", gain=NOT_DECIDED)
        self.assertIn("no answer within", " ".join(o["transport"]["reasons"]))

    def test_malformed_answers_end_in_a_transport_failure(self):
        for kind in ("no JSON", "NaN", "record without fields", "records missing"):
            with self.subTest(kind=kind):
                self.check(self.run_example("malformed", kind), "INVALID", transport="FAIL", gain=NOT_DECIDED)

    def test_valid_negative_result(self):
        """Keeps every rule and has no gain: a valid experiment with a negative answer."""
        self.check(self.run_example("negative"), "VALID", transport="PASS", integrity="PASS", eligibility="ELIGIBLE", gain="NOT_DEMONSTRATED", state="NOT_SUPPORTED")

    def test_compliant_candidate_with_a_gain(self):
        self.check(self.run_example("compliant", plan=Plan(mechanisms=("storage",), samples=CUTOFF + 30_000, prefix_runs=1)), "VALID", transport="PASS", integrity="PASS", eligibility="ELIGIBLE", gain="DEMONSTRATED", state="SUPPORTED")


def rows(plan: "Plan", skills: tuple = (0.2, 0.3, 0.3), **changes: object) -> list[dict]:
    """Made-up rows of all cases, for the verdict alone."""
    out = []
    for m in plan.mechanisms:
        for i in range(plan.units):
            part = {"scored": changes.get("scored", 100), "coverage": changes.get("scored", 100) / 100, "skills": dict(zip(scoring.COMPARISONS, (None if s is None else s + 0.001 * i for s in skills)))}
            score = {"unit": f"{m[:3]}{i}", "faults": [], "eligible": 100, "false": changes.get("false", 0), "late": 0, "horizons": {"next_event": part}}
            out.append({"unit": f"{m[:3]}{i}", "mechanism": m, "transport": None, "violations": [], "comparisons": 7, "score": score, "diagnostics": {"next_event": {"own_reset_vs_reference": changes.get("ablation", 0.0), "own_memoryless_vs_reference": changes.get("ablation", 0.0)}}})
    return out


@needed
class Verdict(unittest.TestCase):
    """judge() on made-up rows: it may withhold a statement of the frozen rule, never add one."""

    def status(self, result: dict, mechanism: str = "storage") -> tuple:
        o = result["outcomes"]
        return result["evaluation"], o["predictive_gain"][mechanism]["status"], o["state_attribution"][mechanism]["status"]

    def test_positive_negative_and_invalid_are_three_things(self):
        self.assertEqual(self.status(evaluation.judge(rows(Plan()))), ("VALID", "DEMONSTRATED", "SUPPORTED"))
        self.assertEqual(self.status(evaluation.judge(rows(Plan(), (-0.1, 0.0, 0.0)))), ("VALID", "NOT_DEMONSTRATED", "NOT_SUPPORTED"))
        self.assertEqual(self.status(evaluation.judge(rows(Plan(), (None, None, None), scored=0))), ("INVALID", NOT_DECIDED, NOT_DECIDED))
        self.assertEqual(evaluation.judge(rows(Plan(), (-0.1, 0.0, 0.0)))["finding"]["positive_control"], "NOT_DEMONSTRATED")
        self.assertIsNone(evaluation.judge([])["finding"])

    def test_frozen_limits_are_enforced(self):
        for name, changed in {"coverage 0.94": {"scored": 94}, "six false announcements": {"false": 6}}.items():
            with self.subTest(limit=name):
                self.assertEqual(self.status(evaluation.judge(rows(Plan(), **changed)))[0], "INVALID")
        for name, changed in {"coverage 0.95": {"scored": 95}, "five false announcements": {"false": 5}}.items():
            with self.subTest(limit=name):
                self.assertEqual(self.status(evaluation.judge(rows(Plan(), **changed)))[0], "VALID")

    def test_one_missing_case_makes_the_experiment_invalid(self):
        result = evaluation.judge(rows(Plan())[1:])
        self.assertEqual((result["evaluation"], result["outcomes"]["transport"]["status"]), ("INVALID", "FAIL"))

    def test_one_violation_anywhere_discredits_every_forecast(self):
        for field in ("violations", "faults"):
            bad = rows(Plan())
            (bad[-1] if field == "violations" else bad[-1]["score"])[field] = ["found"]
            result = evaluation.judge(bad)
            with self.subTest(field=field):
                self.assertEqual(self.status(result), ("INVALID", NOT_DECIDED, NOT_DECIDED))
                self.assertIsNone(result["outcomes"]["predictive_gain"]["storage"]["measured"])

    def test_one_ineligible_system_leaves_the_others_decided(self):
        bad = rows(Plan())
        next(r for r in bad if r["mechanism"] == "drift")["score"]["horizons"]["next_event"]["coverage"] = 0.5
        result = evaluation.judge(bad)
        self.assertEqual(self.status(result), ("INVALID", "DEMONSTRATED", "SUPPORTED"))
        self.assertEqual(self.status(result, "drift"), ("INVALID", NOT_DECIDED, NOT_DECIDED))

    def test_missing_ablations_leave_the_gain_undecided_but_measured(self):
        """The frozen rule makes a study with an undefined skill INVALID. The number stays visible, without a decision."""
        o = evaluation.judge(rows(Plan(), (0.2, None, None)))["outcomes"]
        self.assertEqual((o["predictive_gain"]["storage"]["status"], o["state_attribution"]["storage"]["status"]), (NOT_DECIDED, NOT_DECIDED))
        self.assertAlmostEqual(o["predictive_gain"]["storage"]["measured"]["mean_skill"], 0.2025)

    def test_never_more_generous_than_the_frozen_rule(self):
        rng, plan = random.Random(0), Plan(mechanisms=("storage", "drift"))
        seen = set()
        for _ in range(400):
            made = rows(plan, tuple(rng.choice((None, -0.1, 0.04, 0.05, 0.06, 0.3)) for _ in range(3)), scored=rng.choice((0, 94, 95, 100)), false=rng.choice((0, 5, 6)), ablation=rng.choice((None, -0.2, 0.0)))
            for row in made:
                if rng.random() < 0.01:
                    row["violations"] = ["x"]
            result = evaluation.judge(copy.deepcopy(made), plan)
            for m in plan.mechanisms:
                frozen = scoring.decide([r["score"] for r in made if r["mechanism"] == m])
                _, gain, state = self.status(result, m)
                seen.add((gain, state))
                self.assertTrue(gain != "DEMONSTRATED" or frozen["predictive_gain"])
                self.assertTrue(state != "SUPPORTED" or frozen["state_attribution"])
                self.assertTrue(result["evaluation"] != "VALID" or frozen["status"] == "SCORED")
        self.assertGreater(len(seen), 4)


@needed
class Rounds(Limited):
    """Commitment, public word, evaluation, lock and reveal."""

    FIELDS = {"round": 1, "purpose": "rehearsal", "candidate_head": HEAD, "amendment_sha256": "a" * 64}

    def repository(self, folder: Path) -> str:
        """A small candidate repository with one committed and one uncommitted file."""
        git = lambda *a: subprocess.run(["git", "-C", str(folder), "-c", "user.name=t", "-c", "user.email=t@example.invalid", *a], check=True, capture_output=True, text=True).stdout.strip()
        git("init", "-q")
        (folder / "candidate.py").write_text((HERE / "candidate_examples.py").read_text(encoding="utf-8"), encoding="utf-8")
        git("add", ".")
        git("commit", "-q", "-m", "candidate")
        (folder / "notes.txt").write_text("not committed", encoding="utf-8")
        return git("rev-parse", "HEAD")

    def test_commitment_and_key_bind_everything(self):
        secret, other = b"s" * 32, b"t" * 32
        marks = {rounds.commitment(secret, self.FIELDS), rounds.commitment(other, self.FIELDS)}
        keys = {rounds.round_key(secret, self.FIELDS, "word one"), rounds.round_key(other, self.FIELDS, "word one"), rounds.round_key(secret, self.FIELDS, "word two")}
        for name, value in {"round": 2, "purpose": "evaluation", "candidate_head": "0" * 40, "amendment_sha256": "b" * 64}.items():
            marks.add(rounds.commitment(secret, {**self.FIELDS, name: value}))
            keys.add(rounds.round_key(secret, {**self.FIELDS, name: value}, "word one"))
        self.assertEqual((len(marks), len(keys)), (6, 7))
        with self.assertRaises(rounds.Refused):
            rounds.commitment(b"short", self.FIELDS)

    def test_opening(self):
        with tempfile.TemporaryDirectory() as folder:
            public, private = Path(folder) / "public", Path(folder) / "private.json"
            for head in ("abc1234", HEAD.upper(), ""):
                with self.subTest(head=head), self.assertRaises(rounds.Refused):
                    rounds.open_round(1, head, public, private)
            data = rounds.open_round(1, HEAD, public, private)
            secret = json.loads(private.read_text(encoding="utf-8"))["secret"]
            self.assertEqual(stat.S_IMODE(private.stat().st_mode), 0o600)
            self.assertNotIn(secret, (public / "round.json").read_text(encoding="utf-8"))
            self.assertEqual(data["commitment"], rounds.commitment(bytes.fromhex(secret), data))
            with self.assertRaises(rounds.Refused):                 # no second draw for the same round
                rounds.open_round(1, HEAD, public, private)

    def test_only_committed_files_reach_the_candidate(self):
        with tempfile.TemporaryDirectory() as folder, tempfile.TemporaryDirectory() as target:
            head = self.repository(Path(folder))
            self.assertEqual(sorted(p.name for p in rounds.export(Path(folder), head, Path(target)).iterdir()), ["candidate.py"])
            with self.assertRaises(rounds.Refused):
                rounds.export(Path(folder), HEAD, Path(target))

    @box
    def test_a_round_from_opening_to_repetition(self):
        plan = Plan(mechanisms=("storage",), units=1, samples=CUTOFF + 2000, prefix_runs=1)
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            (folder / "candidate").mkdir()
            head = self.repository(folder / "candidate")
            fields = rounds.open_round(1, head, folder / "public", folder / "private.json", "rehearsal")
            secret = bytes.fromhex(json.loads((folder / "private.json").read_text(encoding="utf-8"))["secret"])
            conduct = lambda f=fields, s=secret, w="a public word": rounds.conduct(f, s, w, [sys.executable, "candidate.py", "empty"], folder / "candidate", "candidate", (), plan, 1)
            first, second, other = conduct(), conduct(), conduct(w="another word")
            self.assertEqual(rounds.lock(first), rounds.lock(second))
            self.assertNotEqual(first["units"][0]["unit"], other["units"][0]["unit"])
            self.assertEqual((first["evaluation"], first["outcomes"]["eligibility"]["scored"]), ("INVALID", 0))
            self.assertNotIn(secret.hex(), json.dumps(first) + json.dumps(rounds.lock(first)))
            for wrong in ({"s": b"x" * 32}, {"w": "short"}, {"f": {**fields, "amendment_sha256": "0" * 64}}, {"f": {**fields, "purpose": "evaluation"}}):
                with self.subTest(wrong=list(wrong)), self.assertRaises(rounds.Refused):
                    conduct(**wrong)

    def test_spent_rounds_are_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            data = rounds.open_round(1, HEAD, folder, folder / "private.json")
            register = folder / "register.json"
            register.write_text(json.dumps({"rounds": [{"commitment": data["commitment"], "state": "revealed"}]}), encoding="utf-8")
            arguments = ["run", "--public", str(folder), "--private", str(folder / "private.json"), "--word", "a public word", "--candidate", "true", "--checkout", str(folder), "--out", str(folder / "out")]
            with mock.patch.object(rounds, "REGISTER", register), mock.patch("sys.stderr"):
                self.assertEqual(rounds.main(arguments), 2)
            self.assertFalse((folder / "out").exists())


@needed
class Freeze(unittest.TestCase):
    """The first freeze and its results stay as they were; the amendment is a separate version."""

    @classmethod
    def setUpClass(cls):
        cls.rules = json.loads(rounds.AMENDMENT.read_text(encoding="utf-8"))

    def test_frozen_files_and_results_are_untouched(self):
        self.assertEqual(self.rules["frozen_files"], study.FREEZE["files"])
        self.assertEqual(study.frozen_files(), study.FREEZE["files"])
        for name, expected in self.rules["preserved"].items():
            self.assertEqual(rounds.digest(HERE.parent / name), expected, name)
        self.assertEqual(rounds.digest(HERE.parent / "reports/claude/R5B_PROTOCOL.md"), study.FREEZE["protocol_sha256"])

    def test_thresholds_are_the_frozen_ones(self):
        self.assertEqual(self.rules["thresholds"], study.FREEZE["decision"])
        self.assertEqual((scoring.MARGIN, scoring.LEVEL, scoring.UNITS, scoring.LEAST_COVERAGE, scoring.MOST_FALSE, scoring.TIE),
                         tuple(self.rules["thresholds"][k] for k in ("margin", "one_sided_level", "units_per_study", "least_coverage", "most_false", "tie")))
        self.assertEqual(self.rules["design"], {"mechanisms": list(Plan().mechanisms), "units": Plan().units, "samples": Plan().samples, "prefix_runs": Plan().prefix_runs})

    def test_files_of_the_amendment_are_the_recorded_ones(self):
        self.assertEqual(rounds.changed_files(), [])

    def test_the_superseded_route_still_shows_the_reported_defect(self):
        """Kept as evidence: the frozen F5b accepts a candidate without any forecast. Its results are refused."""
        with mock.patch.object(study, "MECHANISMS", ("storage",)), mock.patch.object(study, "UNITS", 1), mock.patch.object(study, "drive", lambda *a, **k: []), ThreadPoolExecutor(1) as pool:
            old = study.candidate(pool, ["unused"], HEAD, "candidate")
        self.assertEqual((old["status"], sum(u["horizons"]["next_event"]["scored"] for u in old["units"])), ("PASS", 0))
        with self.assertRaises(SystemExit):
            forecast_summary.compact(json.dumps({"experiments": [old]}).encode())


if __name__ == "__main__":
    unittest.main()
