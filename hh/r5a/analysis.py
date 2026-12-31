"""Two-channel locked forecasts. Keep the targets outside the fitting interfaces."""
from dataclasses import dataclass
from hashlib import sha256

import numpy as np

from . import CFG, CHANNELS, MODELS, Unavailable, encode, fingerprint, require
from .beats import harmonics, state_flow, test_harmonics, train_harmonics
from .fit import Trained, fit
from .score import Evaluation, bootstrap, gather, summarize


@dataclass(frozen=True)
class Lock:
    model: Trained
    predictions: dict
    model_hash: str
    prediction_hash: str

    @staticmethod
    def digest(predictions):
        return sha256(encode(sorted(predictions))+fingerprint(
            *(predictions[k] for k in sorted(predictions))).encode()).hexdigest()

    @classmethod
    def seal(cls, model, predictions):
        for p in predictions.values():
            p.flags.writeable = False
        return cls(model, predictions, model.digest(), cls.digest(predictions))

    def verify(self):
        require(self.model.digest() == self.model_hash and
                self.digest(self.predictions) == self.prediction_hash, "target contamination or mutated lock")

    def report(self):
        return dict(parameters_sha256=self.model_hash, predictions_sha256=self.prediction_hash,
                    **self.model.report)


def forecast(Ptrain, Ytrain, Ptest, period, *, state=None, models=MODELS):
    """Training Q is the only flow argument. Optional state inputs are pressure and boundaries."""
    model = fit(Ptrain, Ytrain, period, models=models)
    estimates = model.predict(Ptest)
    if state is not None and "RCR" in estimates:
        p, part = state
        comp = model.report["models"]["RCR"]["parameters"]
        require(len(p) == part.total, "pressure length")
        for name, reset in (("continuous", None), ("reset", part.edges[:-1])):
            q = state_flow(p, comp["Rp"], comp["Rd"], comp["C"], reset_edges=reset)
            estimates[name] = test_harmonics(q, part)
    return Lock.seal(model, estimates)


def spectral_locks(p, q, period, **opts):
    n = len(p)//2
    locked, errors = {}, {}
    for ch in CHANNELS:
        try:
            require(ch in q and len(q[ch]) == len(p), "missing or incomplete column")
            locked[ch] = forecast(p[:n], q[ch][:n], p[n:], period, **opts)
        except Unavailable as exc:
            errors[ch] = invalid(exc)
    return locked, errors


def sample_locks(p, q, part):
    require(len(p) == part.total, "pressure shape")
    p_train, p_test = train_harmonics(p, part), test_harmonics(p, part)
    locked, errors = {}, {}
    for ch in CHANNELS:
        try:
            require(ch in q and len(q[ch]) == len(p), "missing or incomplete column")
            locked[ch] = forecast(p_train, train_harmonics(q[ch], part), p_test, part.period,
                                  state=(p, part))
        except Unavailable as exc:
            errors[ch] = invalid(exc)
    return locked, errors


def invalid(exc):
    return dict(status="INVALID", reason=str(exc), harmonics=getattr(exc, "harmonics", []))


def compare_locks(first, second):
    for pair in (first, second):
        for obj in pair.values():
            obj.verify()
    require(set(first) == set(second) == set(CHANNELS), "incomplete lock")
    matched = {ch: dict(training=first[ch].model_hash == second[ch].model_hash,
                        predictions=first[ch].prediction_hash == second[ch].prediction_hash,
                        mask=np.array_equal(first[ch].model.mask, second[ch].model.mask)) for ch in CHANNELS}
    require(all(all(row.values()) for row in matched.values()), "target contamination changed forecasts")
    return matched


def evaluate(locked, targets, errors, *, intervals=True):
    """Only call once both channels have been locked or explicitly marked unavailable."""
    require(set(locked).isdisjoint(errors) and set(locked) | set(errors) == set(CHANNELS),
            "missing status")
    pair, reports, scores = {}, dict(errors), {}
    for ch, obj in locked.items():
        obj.verify()
        try:
            require(ch in targets, "no held-out column")
            e = Evaluation(obj.model, obj.predictions, targets[ch])
            row = summarize(e)
            obj.verify()
            scores[ch] = row
            pair[ch] = e
            reports[ch] = dict(status="OK", training=obj.report(), scores=row)
        except Unavailable as exc:
            reports[ch] = dict(**invalid(exc), training=obj.report())
    equal = gather(scores)
    result = dict(channels=reports, equal=equal, beats_independent=False,
                  status="OK" if equal["direction"]["D"] is not None else "UNAVAILABLE")
    if intervals:
        result["paired_resampling"] = bootstrap(pair)
    return result


def analyze_spectra(p, q, period, *, intervals=True, check=True, models=MODELS):
    locked, errors = spectral_locks(p, q, period, models=models)
    n = len(p)//2
    audit = None
    if check and not errors:
        fake = {ch: y.copy() for ch, y in q.items()}
        for y in fake.values():
            y[n:] = -y[n:]*2. + 1.5
        repeated, _ = spectral_locks(p, fake, period, models=models)
        audit = compare_locks(locked, repeated)
    result = evaluate(locked, {ch: y[n:] for ch, y in q.items()}, errors, intervals=intervals)
    result.update(leakage=audit, partition=dict(beats=len(p), train=n, test=len(p)-n, training_period_s=period))
    return result, locked


def analyze_samples(p, q, part):
    locked, errors = sample_locks(p, q, part)
    audit = None
    if not errors:
        fake = {ch: y.copy() for ch, y in q.items()}
        for y in fake.values():
            y[part.cut:] = 10.-2.*y[part.cut:]  # includes the first boundary
        repeated, _ = sample_locks(p, fake, part)
        audit = compare_locks(locked, repeated)
    targets = {}
    for ch in tuple(locked):
        try:
            targets[ch] = test_harmonics(q[ch], part)
        except Unavailable as exc:
            errors[ch] = invalid(exc)
            del locked[ch]
    result = evaluate(locked, targets, errors)
    result.update(leakage=audit, partition=part.summary())
    return result, locked
