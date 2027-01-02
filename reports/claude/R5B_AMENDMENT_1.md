# R5B amendment 1: evaluation of a candidate

Version 1.1.0, 2027-01-02. It amends protocol 1.0.0 ([R5B_PROTOCOL.md](R5B_PROTOCOL.md), frozen at `b73b4f18208990a2202218b0046685b39a9a6a3c`). No R5B candidate had been seen when it was written. Synthetic signals only.

## 1. Scope

**Only the evaluation of a candidate changes (test F5b).** These stay byte-identical: the protocol, the five frozen program files, the freeze record, the released seeds and the results of the 1,152 units. All thresholds stay as frozen: margin 0.05, one-sided 95 % limit, six units per system, coverage at least 0.95, false announcements at most 0.05.

**Principle: the amendment may withhold a statement of the frozen rule, never add one.** A test checks this on 400 random outcomes.

The candidate part of `forecast_study.py` is superseded. It still runs, because the frozen file is unchanged, but `forecast_summary.py` refuses its F5b results.

## 2. Changes

| | Before | Now | Why |
|---|---|---|---|
| C1 | case names such as `candidate-storage-0` | 24 random hexadecimal digits, another name in every run | the name revealed the mechanism |
| C2 | fixed order by mechanism | order drawn from the secret key | the order revealed the mechanism |
| C3 | seeds follow from the candidate's public commit | 128-bit seeds from a secret key, see section 4 | a candidate that knows its commit could rebuild every case |
| C4 | eight public cases counted as evidence | public cases serve only the interface test `smoke` | they were known beforehand |
| C5 | ordinary child process | closed box, see section 5 | it saw the evaluator's files, processes and variables, and could keep files between cases |
| C6 | no time limit | 120 s per answer, 30 minutes per run | a silent candidate blocked the evaluator for ever |
| C7 | malformed records could stop the evaluator | every record is checked; a defect is a transport failure | a crash is no result |
| C8 | one status for everything | six separate outcomes, see section 3 | a candidate without any forecast received PASS |
| C9 | prefix tests without any record counted as passed | NOT_TESTED | nothing had been tested |
| C10 | no test of the name | the same signals under another name must give the same forecasts | dependence on metadata |
| C11 | the candidate's own variants without a store were believed | a state claim also needs variants that are at most 5 % worse than the frozen reference's | bad variants on purpose make any store look useful |

C11 is a new condition. It uses the frozen margin and can only prevent a claim.

## 3. Outcomes

| Outcome | Question | Values |
|---|---|---|
| Transport | did the process keep the interface? | PASS, FAIL |
| Integrity | sealed in order, causal, independent of its name? | PASS, FAIL, NOT_TESTED |
| Eligibility, per system | do the frozen requirements on coverage, false announcements, completeness and defined skills hold? | ELIGIBLE, INVALID |
| Predictive gain, per system | better than the strong baseline by more than the margin? | DEMONSTRATED, NOT_DEMONSTRATED, NOT_DECIDED |
| State attribution, per system | also better than its own variants without a store? | SUPPORTED, NOT_SUPPORTED, NOT_DECIDED |
| Physiology | vessel or sensor? | always NOT_IDENTIFIABLE |

**The experiment is VALID or INVALID.** It is VALID only if transport and integrity pass and all eight systems are eligible. VALID is no praise.

- **Valid negative result:** VALID, and gain NOT_DEMONSTRATED. This says something about the candidate.
- **Invalid experiment:** INVALID, and the decisions are NOT_DECIDED. This says nothing about the candidate.
- If transport or integrity fails in one case, no forecast of the candidate is used in any system.
- If one system is ineligible, the others keep their decision, but the experiment stays INVALID.

**Missing variants without a store.** The frozen protocol makes a study with an undefined skill INVALID. I did not relax this. A candidate must therefore supply `NAME`, `NAME_reset` and `NAME_memoryless`. If they are missing, the measured gain is shown as a number without a decision.

## 4. Fresh cases by commitment and reveal

1. **Candidate.** Its author publishes the full commit. Nothing starts before that.
2. **Commitment.** The evaluator draws 32 random bytes and publishes `round.json`. It holds the SHA-256 of secret, round, candidate commit and digest of this amendment.
3. **Word.** Afterwards another person, normally the project owner, publishes a word of their choice, for example as a comment on the pull request.
4. **Evaluation.** Key = HMAC-SHA256(secret; round, commit, amendment, word). Names, seeds and order follow from the key. The committed files of the candidate are exported without history and run in the box.
5. **Lock.** The evaluator publishes `lock.json`, the digests of the result and of all ledgers.
6. **Reveal.** The evaluator publishes the secret. Everybody can repeat the run and compare it with the lock. The round is marked in `data/r5b_rounds.json` and its cases are spent.

| Who could cheat? | What prevents it |
|---|---|
| The candidate looks up its cases | it never sees the secret, and the seeds cannot be guessed |
| The evaluator picks convenient cases | the word comes after the commitment |
| The evaluator changes the rules later | the commitment contains the digest of the rules |
| The evaluator changes the result | the lock is published before the secret, and the run can be repeated |
| Somebody uses old cases again | spent rounds are refused |

**Rule for lost or abandoned rounds.** Every opened round stays in the register, also if it has no result. If the secret is lost, the round is void and a new one is opened in public.

## 5. What the box does and does not do

It has no network, no other process, no capabilities and no writable place that survives. Home folders, temporary folders and the evaluator's repository are covered. The environment holds only a few harmless variables.

**Limits of isolation**

- It is a set of Linux namespaces on a shared kernel, not a virtual machine. A flaw in the kernel could open it.
- It needs Linux. On other systems the tests of the box are skipped and no round can be run.
- Folders given with `--expose`, such as a Python environment, can be read. They must not contain anything secret.

**Limits of blinding**

- **The signals themselves carry the mechanism.** The generator is public. A candidate may classify a recording from its training half. Only labels are hidden, not content.
- The evaluator knows everything during the evaluation. The procedure makes cheating visible, not impossible. It fails if evaluator and word-giver work together.
- Commit dates are only claims. The order of commitment and word must be taken from GitHub's own times.
- The secret lies in a cloud session that is not durable.

## 6. Limits of the evaluation itself

- **One study of six units per system.** Without a true gain above the margin, each decision is wrong with at most 5 % probability under the usual assumptions. Over eight systems at least one wrong gain can then occur with up to 34 %. The frozen protocol has no correction for this, and I added none. Every gain must be reported together with all eight results.
- The candidate chooses its own trigger times within 10 ms before and 80 ms after the true onset. Late triggers see more of the pulse. They are counted and reported, not limited.
- The variants without a store are made by the candidate. C11 catches weak ones, not unfair ones. Somebody must read their code before a state claim is quoted.
- A gain is no evidence of memory: in the frozen study a drifting resistance gave +0.077 without any store.
