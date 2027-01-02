"""R5B amendment 1: fresh cases for one candidate by commitment, public word, evaluation and reveal.

    1. open    the evaluator draws a secret and publishes only its commitment, for one candidate commit
    2. word    afterwards another person publishes a word of their choice
    3. run     cases, names and order follow from secret, candidate commit and word; results are locked
    4. reveal  the evaluator publishes the secret; everybody can repeat the run

    python validation/candidate_rounds.py smoke  --candidate "CMD" --root DIR
    python validation/candidate_rounds.py open   --round 1 --head SHA --public FOLDER --private FILE
    python validation/candidate_rounds.py run    --public FOLDER --private FILE --word TEXT --candidate "CMD" --checkout DIR --out FOLDER
    python validation/candidate_rounds.py reveal --public FOLDER --private FILE --out FOLDER
    python validation/candidate_rounds.py verify --public FOLDER --candidate "CMD" --checkout DIR --out FOLDER

The evaluator cannot choose convenient cases, because the word comes after the commitment. The
candidate cannot know them, because it never sees the secret. smoke uses public cases and tests
the interface only; it is never evidence. See reports/claude/R5B_AMENDMENT_1.md.

Exit status: 0 valid experiment (also with a negative result), 1 invalid, 2 refused.
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
import re
import secrets
import shlex
import subprocess
import sys
import tarfile
import tempfile
from io import BytesIO
from pathlib import Path

from candidate_evaluation import VALID, Plan, evaluate
from candidate_process import box_available
from forecast_score import canonical

HERE = Path(__file__).resolve().parent
AMENDMENT, REGISTER = HERE / "data/r5b_amendment_1.json", HERE / "data/r5b_rounds.json"
DOMAIN = "healthhub-r5b-candidate-v1"
PUBLIC = ("round", "purpose", "candidate_head", "amendment_sha256")
PUBLIC_KEY = hashlib.sha256(b"public cases for interface tests, never evidence").digest()


class Refused(RuntimeError):
    """The procedure was not kept."""


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def need(condition: object, message: str) -> None:
    if not condition:
        raise Refused(message)


def commitment(secret: bytes, fields: dict) -> str:
    """Binds the secret to round, purpose, candidate commit and rules."""
    need(len(secret) == 32, "the secret needs 32 bytes")
    return hashlib.sha256(canonical({"domain": DOMAIN, **{k: fields[k] for k in PUBLIC}, "secret": secret.hex()})).hexdigest()


def round_key(secret: bytes, fields: dict, word: str) -> bytes:
    """Key of all cases. Needs the secret and everything that was published, the word included."""
    return hmac.new(secret, canonical({"domain": DOMAIN, **{k: fields[k] for k in PUBLIC}, "word": word}), hashlib.sha256).digest()


def changed_files() -> list[str]:
    """Files of the freeze or of the amendment that differ from their recorded digests."""
    rules = json.loads(AMENDMENT.read_text(encoding="utf-8"))
    return [n for n, d in {**rules["frozen_files"], **rules["files"]}.items() if digest(HERE / n) != d]


def spent(mark: str) -> bool:
    return any(r["commitment"] == mark and r["state"] != "open" for r in json.loads(REGISTER.read_text(encoding="utf-8"))["rounds"])


def write(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8", newline="\n")


def read(path: Path) -> dict:
    need(path.is_file(), f"{path.name} is missing")
    return json.loads(path.read_text(encoding="utf-8"))


# --------------------------------------------------------------------------
# Steps
# --------------------------------------------------------------------------

def open_round(number: int, head: str, public: Path, private: Path, purpose: str = "evaluation") -> dict:
    need(re.fullmatch("[0-9a-f]{40}", head), "the full commit of the candidate is needed first")
    need(not changed_files(), "changed since the amendment: " + ", ".join(changed_files()))
    need(not private.exists() and not (public / "round.json").exists(), "this round was opened before")
    fields = {"round": number, "purpose": purpose, "candidate_head": head, "amendment_sha256": digest(AMENDMENT)}
    secret = secrets.token_bytes(32)
    with open(os.open(private, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as file:
        json.dump({"secret": secret.hex()}, file)
    data = {"schema": "healthhub.claude.r5b-round.v1", **fields, "commitment": commitment(secret, fields)}
    write(public / "round.json", data)
    return data


def export(checkout: Path, head: str, target: Path) -> Path:
    """The committed files of the candidate and nothing else: no history, no changes, no extra files."""
    def git(*args: str) -> bytes:
        done = subprocess.run(["git", "-C", str(checkout), *args], capture_output=True)
        need(done.returncode == 0, "the folder of the candidate is not a usable Git checkout")
        return done.stdout
    need(git("rev-parse", "HEAD").decode().strip() == head, "the checkout is not at the commit of this round")
    with tarfile.open(fileobj=BytesIO(git("archive", head))) as archive:
        archive.extractall(target, filter="data")
    return target


def conduct(fields: dict, secret: bytes, word: str, command: list[str], checkout: Path, model: str, expose: tuple[str, ...], plan: Plan = Plan(), workers: int = 4) -> dict:
    """Evaluate the committed candidate on the cases of the round."""
    need(fields["commitment"] == commitment(secret, fields), "the secret does not match the commitment")
    need(fields["amendment_sha256"] == digest(AMENDMENT) and not changed_files(), "the rules changed after this round was opened")
    need(len(word.strip()) >= 8, "a public word of at least eight characters from another person is needed")
    need(plan == Plan() or fields["purpose"] == "rehearsal", "only the full frozen design can be evaluated")
    need(box_available(), "a round needs the closed box (Linux namespaces)")
    with tempfile.TemporaryDirectory() as folder:
        result = evaluate(command, round_key(secret, fields, word), plan, model, export(checkout, fields["candidate_head"], Path(folder)), expose, box=True, workers=workers)
    return {**{k: fields[k] for k in (*PUBLIC, "commitment")}, "word": word, **result}


def lock(result: dict) -> dict:
    """What is published before the reveal: digests only."""
    return {"schema": "healthhub.claude.r5b-lock.v1", "commitment": result["commitment"], "word": result["word"], "result_sha256": hashlib.sha256(canonical(result)).hexdigest(), "ledgers": sorted(filter(None, (u["ledger_sha256"] for u in result["units"])))}


def summary(result: dict) -> str:
    o = result["outcomes"]
    lines = [f"experiment {result['evaluation']}", f"  transport    {o['transport']['status']}", f"  integrity    {o['integrity']['status']} ({o['integrity']['comparisons']} comparisons)", f"  eligibility  {o['eligibility']['status']} ({o['eligibility']['scored']} of {o['eligibility']['eligible']} beats scored)"]
    lines += [f"  {m:13}gain {o['predictive_gain'][m]['status']}, state {o['state_attribution'][m]['status']}" for m in o["predictive_gain"]] + [f"  physiology   {o['physiology']}"]
    if result["purpose"] == "rehearsal":
        lines.insert(0, "REHEARSAL: no evidence about any candidate")
    return "\n".join(lines + [f"  reason: {r}" for r in [*o["transport"]["reasons"], *o["integrity"]["reasons"]][:5]])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=("smoke", "open", "run", "reveal", "verify"))
    for name in ("--public", "--private", "--root", "--checkout", "--out"):
        parser.add_argument(name, type=Path)
    for name in ("--head", "--word", "--candidate"):
        parser.add_argument(name)
    parser.add_argument("--round", type=int)
    parser.add_argument("--model", default="candidate", help="name of the primary forecast; its variants are NAME_reset and NAME_memoryless")
    parser.add_argument("--expose", action="append", default=[], help="a folder that the candidate may read, such as its Python environment")
    parser.add_argument("--rehearsal", action="store_true", help="open a round whose result is no evidence")
    args = parser.parse_args(argv)
    try:
        need(all(getattr(args, n) is not None for n in {"smoke": ("candidate", "root"), "open": ("round", "head", "public", "private"), "run": ("public", "private", "word", "candidate", "checkout", "out"), "reveal": ("public", "private", "out"), "verify": ("public", "candidate", "checkout", "out")}[args.step]), "an argument of this step is missing")
        command = shlex.split(args.candidate) if args.candidate else []
        if args.step == "smoke":
            result = evaluate(command, PUBLIC_KEY, Plan(units=1, prefix_runs=2), args.model, args.root, tuple(args.expose))
            o = result["outcomes"]
            print(f"interface {o['transport']['status']}, integrity {o['integrity']['status']}, {o['eligibility']['scored']} of {o['eligibility']['eligible']} beats scored on public cases. This is no evidence.")
            print("\n".join([*o["transport"]["reasons"], *o["integrity"]["reasons"]][:10]))
            return int(o["transport"]["status"] != "PASS" or o["integrity"]["status"] != "PASS" or not o["eligibility"]["scored"])
        if args.step == "open":
            data = open_round(args.round, args.head, args.public, args.private, "rehearsal" if args.rehearsal else "evaluation")
            print(f"commitment {data['commitment']}\nPublish round.json now. Ask another person for a public word afterwards.")
            return 0
        fields = read(args.public / "round.json")
        if args.step == "reveal":
            secret, result = bytes.fromhex(read(args.private)["secret"]), read(args.out / "result.json")
            need(fields["commitment"] == commitment(secret, fields), "the secret does not match the commitment")
            need(read(args.public / "lock.json") == lock(result), "publish lock.json of this result before the reveal")
            write(args.public / "reveal.json", {"schema": "healthhub.claude.r5b-reveal.v1", "commitment": fields["commitment"], "secret": secret.hex(), "word": result["word"]})
            print("Publish reveal.json and mark the round as revealed in data/r5b_rounds.json. Its cases are spent.")
            return 0
        if args.step == "run":
            need(not spent(fields["commitment"]), "the cases of this round are spent; open a new round")
            need(not (args.public / "lock.json").exists(), "this round has a result already")
            secret, word = bytes.fromhex(read(args.private)["secret"]), args.word
        else:
            shown = read(args.public / "reveal.json")
            secret, word = bytes.fromhex(shown["secret"]), shown["word"]
        result = conduct(fields, secret, word, command, args.checkout, args.model, tuple(args.expose))
        write(args.out / "result.json", result)
        print(summary(result))
        if args.step == "run":
            write(args.public / "lock.json", lock(result))
            print("Publish lock.json before the reveal.")
        else:
            same = read(args.public / "lock.json") == lock(result)
            print("the repetition agrees with the lock" if same else "THE REPETITION DIFFERS FROM THE LOCK")
            if not same:
                return 1
        return int(result["evaluation"] != VALID)
    except Refused as error:
        print(f"REFUSED: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
