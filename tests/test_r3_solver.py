"""Positive controls and deliberate faults for pulse transport and the two storage ledgers."""
import dataclasses
import importlib.util
import tempfile
from pathlib import Path
import unittest

NUMPY = importlib.util.find_spec("numpy") is not None
if NUMPY:
    import numpy as np
    from hh.pulse.physics import Load, protocol, tube_from, ML, MMHG, renal_load
    from hh.pulse.solver import (SimulationError, initial, periodic, solve, volume_account,
                                 require_conservation, sampled_balance)
    from hh.pulse.cases import gaussian, matrix
    from hh.pulse.boileau import read_flow, checked
    from hh.pulse.reference import reflection


@unittest.skipUnless(NUMPY, "requires NumPy")
class Solver(unittest.TestCase):
    def setUp(self):
        self.cfg = protocol()
        self.t = tube_from(self.cfg["renal"], viscosity=0.)
        self.load = dataclasses.replace(renal_load(self.cfg["renal"], self.t), pv=self.t.pref)
        self.drive = gaussian(.5*ML, .004, .002)
        self.start = initial(self.t, self.load, 24)

    def pulse(self, *, load=None, **kwargs):
        return solve(self.t, load or self.load, "q", self.drive, self.start, .04, 9., **kwargs)

    def test_rest_and_no_mutation(self):
        y, pc = self.start
        w = solve(self.t, self.load, "p", lambda t: np.full_like(t, self.t.pref),
                  self.start, .005, 9.)
        self.assertEqual(pc, w.pc)
        self.assertEqual(w.diagnostics["closure"], 0.)
        self.assertEqual(w.diagnostics["max_cell_mach"], 0.)
        self.assertEqual(w.diagnostics["volume"]["total"]["m3"]["prefix"], 0.)
        self.assertLess(abs(w.trace[:, 1:6:2]).max(), 1e-16)
        self.assertLess(abs(w.state[0]/y[0]-1).max(), 1e-13)
        self.pulse()
        self.assertTrue(np.all(y[0] == self.t.ad) and np.all(y[1] == 0.))

    def test_rcr_outlet_identity_feedback_and_profile(self):
        w = self.pulse(snapshots=[0., .01235, .04])
        t = w.trace
        fields = w.stations()
        self.assertLess(abs(fields[:, 2, 0]-t[:, 6]-self.load.rp*t[:, 5]).max(), 1e-7)
        self.assertLess(abs(t[:, 8]-(t[:, 6]-self.load.pv)/self.load.rd).max(), 1e-17)
        self.assertGreater(np.ptp(t[:, 6]), .1)
        other = self.pulse(load=dataclasses.replace(self.load, cap=self.load.cap/20))
        self.assertGreater(abs(other.trace[:, 5]-t[:, 5]).max(), 1e-11)
        self.assertGreater(abs(other.trace[:, 0]-t[:, 0]).max(), 1e-12)
        ends = w.profiles([0., .04], [0., self.t.length])
        np.testing.assert_allclose(ends[:, :, 0], t[[0, -1]][:, [0, 4]], atol=1e-15)
        self.assertEqual(w.stations([.004]).shape, (1, 3, 3))
        with self.assertRaises(ValueError):
            w.stations([.042])

    def test_faults_against_real_trajectory(self):
        w = self.pulse()
        cfg, cap = self.cfg["solver"], self.load.cap
        ledger = volume_account(w.trace, w.receipts, cap)
        require_conservation(ledger, cfg)
        for fault in ("scale", "orientation", "omit_cap", "omit_tube", "time", "cancellation"):
            t, r = w.trace.copy(), w.receipts.copy()
            if fault == "scale":
                r[:, 1] *= 1e6
            elif fault == "orientation":
                r[:, 1] *= -1
            elif fault == "omit_cap":
                t[:, 6] = t[0, 6]
            elif fault == "omit_tube":
                t[:, 7] = t[0, 7]
            elif fault == "time":
                r[:, 1] = np.roll(r[:, 1], 1)
            else:
                r[2:4, 1] += [1e-10, -1e-10]
            damaged = volume_account(t, r, cap)
            if fault in ("time", "cancellation"):
                self.assertLess(abs(damaged["pipe"]["relative"]["final"]), 1e-6)
            with self.subTest(fault=fault), self.assertRaises(ValueError):
                require_conservation(damaged, cfg)
        sample = sampled_balance(w.trace, w.dt, cap, w.load.pv, len(w.trace)-1)
        self.assertGreater(sample["pipe"]["prefix_relative"], ledger["pipe"]["relative"]["prefix"])

    def test_sign_of_first_return_and_causality(self):
        values = []
        for factor in (.5, 1., 3.):
            load = Load("resistor", self.t.zc*factor, pv=self.t.pref)
            w = solve(self.t, load, "q", gaussian(1e-8, .005, .0015),
                      initial(self.t, load, 100), .034, 9.)
            pm = w.stations()[:, 1, 0]-self.t.pref
            peak = pm[w.time < .018].max()
            echo = pm[(w.time > .019) & (w.time < .031)]
            measured = echo[abs(echo).argmax()]/peak
            self.assertAlmostEqual(measured, reflection(load.rp, self.t.zc), delta=.01)
            values.append(pm)
        self.assertLess(abs(values[2]-values[0])[w.time < .014].max(), 1e-5)

    def test_invalid_drive_nonpositive_area_oversized_step(self):
        for drive in (lambda t: t*np.nan, lambda t: 1., lambda t: t[:-1]):
            with self.assertRaises(ValueError):
                solve(self.t, self.load, "q", drive, self.start, .01, 9.)
        with self.assertRaisesRegex(ValueError, "CFL"):
            self.pulse(steps=1)
        with self.assertRaisesRegex(SimulationError, "CFL"):
            solve(self.t, self.load, "q", self.drive, self.start, .01, 1.)
        for steps in (True, 0, -1, 1.5):
            with self.assertRaises(ValueError):
                self.pulse(steps=steps)
        invalid = self.start[0].copy()
        invalid[0, 7] = 0
        with self.assertRaises(ValueError):
            solve(self.t, self.load, "q", self.drive, (invalid, self.start[1]), .01, 9.)
        with self.assertRaisesRegex(ValueError, "subcritical"):
            solve(self.t, self.load, "q", self.drive,
                  initial(self.t, self.load, 24, q=self.t.ad*self.t.cd), .01, 9.)
        with self.assertRaisesRegex(ValueError, "pressure"):
            solve(self.t, self.load, "p", lambda t: t*0-1e9, self.start, .01, 9.)

    def test_refuse_non_convergence(self):
        with self.assertRaises(SimulationError) as err:
            self.pulse(cfg=dict(self.cfg["solver"], max_newton=1))
        self.assertIn("index", err.exception.detail)
        with self.assertRaisesRegex(ValueError, "nonperiodic"):
            periodic(self.t, self.load, "q", self.drive, self.start, .04, 9.)
        with self.assertRaisesRegex(ValueError, "periodic convergence"):
            periodic(self.t, self.load, "q", lambda t: ML*np.cos(np.pi*2*t/.04),
                     self.start, .04, 9., cfg=dict(self.cfg["solver"], max_cycles=1))

    def test_registered_grid_and_pinned_inputs(self):
        jobs = matrix(self.cfg)
        self.assertEqual(len(jobs), len(set(jobs)))
        self.assertIn(("B", 400, 4), jobs)
        for malformed in ("inflow=(6.5+exec(bad))", "inflow=(6.5)", "inflow=1"):
            with self.assertRaises(ValueError):
                read_flow(malformed)
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp)/"source").write_bytes(b"x")
            with self.assertRaisesRegex(ValueError, "digest"):
                checked(tmp, dict(name="source", bytes=1, sha256="0"*64))
