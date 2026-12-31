"""Independent invariants for the R5A candidate. No animal data or network."""
import importlib.util
from types import SimpleNamespace
import unittest

from hh.r5a import CFG, CHANNELS, MODELS, Unavailable, config, encode, strict_load

HAVE = all(importlib.util.find_spec(k) for k in ("numpy", "scipy"))
if HAVE:
    import numpy as np
    from scipy.linalg import expm

    from hh.r5a import beats
    from hh.r5a.fit import F, fit, response, selection
    from hh.r5a.analysis import analyze_spectra, compare_locks, sample_locks
    from hh.r5a.score import (center, diagnostic, direction, gather, pairing, resample_stats,
                              score, Evaluation)
    from hh.r5a.synthetic import challenge, common_clock, example, row_test


class Contract(unittest.TestCase):
    def test_pending_scope(self):
        self.assertEqual(config()["status"], "candidate_unapproved")
        self.assertEqual(CFG["access"]["allow_only"], "716/1")
        self.assertFalse(CFG["access"]["confirmation_open"])
        self.assertEqual(CFG["primary"], "R5-2")
        self.assertEqual(CFG["harmonics"], list(range(1, 11)))

    def test_json_input(self):
        for payload in ('{"x":1,"x":1}', '[NaN]', '[Infinity]', '[1e9999]'):
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                strict_load(payload)
        with self.assertRaises(ValueError):
            encode({"x": float("nan")})


@unittest.skipUnless(HAVE, "requires NumPy and SciPy")
class Signals(unittest.TestCase):
    def test_known_phase_sign_and_normalization(self):
        t = np.arange(900)/300
        signal = 77+3*np.sin(2*np.pi*t)+7*np.cos(6*np.pi*t-.8)
        c = beats.harmonics(signal, [0, 300, 600, 900])
        np.testing.assert_allclose(c[:, 0], 77., atol=1.e-13)
        np.testing.assert_allclose(c[:, 1], -3j, atol=1.e-13)
        np.testing.assert_allclose(c[:, 3], 7*np.exp(-.8j), atol=1.e-13)
        np.testing.assert_allclose(c[:, 4:], 0, atol=1.e-13)

    def test_half_open_boundary(self):
        y = np.arange(99., dtype=float)
        a = beats.harmonics(y, [0, 44])
        y[44] = 500.
        np.testing.assert_array_equal(a, beats.harmonics(y, [0, 44]))
        with self.assertRaises(Unavailable):
            beats.harmonics(y, [0, 20])

    def test_edges_and_training_only_period(self):
        widths = np.r_[[301]*16, [241]*17]
        e = np.r_[0, widths.cumsum()]
        t = 103.501+np.arange(e[-1]+2)*.001
        part = beats.archive_partition(t, t[e])
        self.assertEqual(part.half, 16)
        self.assertEqual(part.period, .301)
        self.assertEqual(part.summary()["test"], 17)
        self.assertEqual(part.summary()["unused_after"], 2)
        self.assertFalse(part.edges.flags.writeable)

    def test_bad_clock_and_marks(self):
        t = np.arange(12000)/1000.
        for a, b in ((t*1000, t[::300]), (t, t[::100]), (t, [1., 2.]),
                     (t, [0., np.nan]), (t, t[::300][::-1]), (t, [0., 15.])):
            with self.subTest(), self.assertRaises(Unavailable):
                beats.archive_partition(a, b)
        with self.assertRaises(Unavailable):
            beats.Partition.checked(np.arange(40, dtype=float), 10000)

    def test_pressure_detector_rejects_slow_rise(self):
        t = np.arange(300*40)*.001
        p = 70.+13.*np.sin(2*np.pi*t/.300)
        # This was initially (incorrectly) assumed to clear 3 mmHg in 8 ms.
        self.assertLess(np.max(p[8:]-p[:-8]), 3.)
        self.assertEqual(len(beats.pressure_edges(p)), 0)

    def test_pressure_only(self):
        t = np.arange(300*40)*.001
        p = 70.+21.*np.sin(2*np.pi*t/.300)
        self.assertGreater(np.max(p[8:]-p[:-8]), 3.)
        edges = beats.pressure_edges(p)
        self.assertGreaterEqual(len(edges), 38)
        np.testing.assert_array_equal(np.diff(edges), np.full(len(edges)-1, 300))

    def test_flow_unit(self):
        np.testing.assert_allclose(beats.flows([60, 120], "mL/min"), [1, 2])
        with self.assertRaises(Unavailable):
            beats.flows([1, 1.2], "mL/s")

    def test_state_against_augmented_matrix_exponential(self):
        rp, rd, c = 18., 62., .0012
        pressure = 80.+5.*np.sin(np.arange(400)*.14)
        reference = [pressure[0]*rd/(rp+rd)]
        # Exact independent evolution of [Pc, P, dP/dt] during one sample.
        system = np.array([[-(1/rp+1/rd)/c, 1/rp/c, 0.], [0., 0., 1.], [0., 0., 0.]])
        advance = expm(.001*system)
        for x, dx in zip(pressure[:-1], np.diff(pressure), strict=True):
            reference.append((advance@[reference[-1], x, dx/.001])[0])
        q = beats.state_flow(pressure, rp, rd, c)
        np.testing.assert_allclose(q, (pressure-reference)/rp, rtol=0., atol=2.e-13)

    def test_causal_state_and_reset(self):
        a = np.r_[[90.]*41, [80.]*59]
        args = (18., 62., .0012)
        q = beats.state_flow(a, *args)
        qr = beats.state_flow(a, *args, reset_edges=[41])
        self.assertAlmostEqual(qr[41], 1.)
        self.assertLess(q[41], .9)
        a[45:] = 100.
        np.testing.assert_array_equal(q[:45], beats.state_flow(a, *args)[:45])
        with self.assertRaises(Unavailable):
            beats.state_flow(a, -1., *args[1:])

    def test_r3_clock_rank(self):
        result = common_clock()
        self.assertEqual(result["ranks"], [1, 2])
        self.assertLess(result["max_pressure_difference"][1], 1.e-13)
        self.assertGreater(result["max_pressure_difference"][0], .2)
        self.assertEqual(result["independent_clocks_jacobian_rank"], 2)
        self.assertAlmostEqual(result["rows"][1]["recovered_speed"], 12.)


@unittest.skipUnless(HAVE, "requires NumPy and SciPy")
class Identification(unittest.TestCase):
    def setUp(self):
        self.p, self.pair, self.period = example("high")
        self.q = self.pair[CHANNELS[0]]

    def test_all_five_derivatives_against_central_difference(self):
        w = 2*np.pi/self.period*np.arange(1, 11)
        x = np.array([-.6, -2.3, .95, -.45, -2.])
        for size in (2, 3, 4, 5):
            a = x[:size]
            H, J = response(a, w, 80.)
            for j, step in enumerate(np.eye(size)*1.e-6):
                d = (response(a+step, w, 80.)[0]-response(a-step, w, 80.)[0])/2.e-6
                np.testing.assert_allclose(J[:, j], d, rtol=5.e-7, atol=3.e-10)
            self.assertTrue(np.all(np.isfinite(H)))

    def test_recover_contract_and_exact_tie(self):
        model = fit(self.p[:100], self.q[:100], self.period, models=["RCR"])
        row = model.report["models"]["RCR"]
        p = row["parameters"]
        self.assertEqual(row["rank"], 2)
        self.assertAlmostEqual(p["Rp"]+p["Rd"], model.R, places=13)
        self.assertAlmostEqual(p["Rp"], 18., places=10)
        self.assertAlmostEqual(p["C"], .0012, places=12)
        self.assertEqual(row["penalty_sse"], 0.)
        self.assertEqual(len(row["starts"]), F["starts"])

    def test_recover_delay(self):
        p, y, T, _ = challenge("delay_ms", 6., 0)
        model = fit(p[:100], y[:100], T, models=["RCR", "delay"])
        rows = model.report["models"]
        self.assertLess(rows["delay"]["train_sse"], 1.e-20)
        self.assertAlmostEqual(rows["delay"]["parameters"]["delay_ms"], 6., places=8)
        self.assertGreater(rows["RCR"]["train_sse"], .001)

    def test_recover_all_extensions(self):
        w = 2*np.pi*np.arange(1, 11)/self.period
        # Direct rational polynomial, DC intentionally distinct from AC.
        s = 1j*w
        rp, rd, c, L = 13., 28., .0024, .087
        self.q[:, 1:] = self.p[:, 1:]*np.exp(-s*.007)*(1+s*rd*c)/(rp+rd+s*(rp*rd*c+L)+s*s*rd*c*L)
        model = fit(self.p[:100], self.q[:100], self.period)
        row = model.report["models"]["inertia"]
        self.assertLess(row["train_sse"], 1.e-19)
        for k, v in dict(Rp=rp, Rd=rd, C=c, L=L, delay_ms=7., dynamic_ratio=41/80).items():
            self.assertAlmostEqual(row["parameters"][k], v, places=6)
        self.assertEqual(row["rank"], 5)

    def test_single_frequency_rank_and_off_band_transfer(self):
        p, q = self.p.copy(), self.q.copy()
        p[:, 2:] = q[:, 2:] = 0
        model = fit(p[:100], q[:100], self.period, models=["delay"])
        self.assertEqual(model.mask.tolist(), [True]+[False]*9)
        self.assertLess(model.report["models"]["delay"]["rank"], 3)
        m = score(model.predict(p[100:])["free"], q[100:], model.template, model.mask)
        self.assertIsNone(m["values"]["E_all10"])
        self.assertIn("undefined", m["missing"]["E_all10"])

    def test_training_coherence_and_power(self):
        p = np.ones((80, 10), dtype=complex)
        y = p.copy()
        p[:, 0] *= .001
        y[::2, 1] *= -1
        y[:, 2] = 0.
        mask, _, _, _, rows = selection(p, y, self.period)
        self.assertEqual(mask.tolist(), [False]*3+[True]*7)
        self.assertIn("pressure power", rows[0]["reasons"])
        self.assertIn("low coherence", rows[1]["reasons"])
        self.assertIsNone(rows[2]["coherence"])

    def test_no_power_no_mask_nonfinite_wrong_scale(self):
        a, b = self.p.copy(), self.q.copy()
        x, y = a.copy(), b.copy()
        x[:, 1:] = y[:, 1:] = 0.
        bad = np.ones_like(x)
        bad[:, 0] = 80
        incoh = np.ones_like(y)
        incoh[::2, 1:] *= -1
        for p, q in ((x, b), (a, y), (bad, incoh), (a, b*60), (a*133.322, b), (a, b/60), (a, b*np.nan)):
            with self.subTest(), self.assertRaises(Unavailable):
                fit(p, q, self.period)

    def test_no_successful_start(self):
        def failed(*args, **kwargs):
            return SimpleNamespace(success=False, status=0, nfev=1, cost=0., x=np.zeros(2))
        def infinite(*args, **kwargs):
            return SimpleNamespace(success=True, status=1, nfev=1, cost=np.inf, x=np.zeros(2))
        for solver in (failed, infinite):
            model = fit(self.p, self.q, self.period, models=["RCR"], optimizer=solver)
            self.assertNotIn("RCR", model.predict(self.p))
            row = model.report["models"]["RCR"]
            self.assertEqual(row["status"], "FAILED")
            self.assertFalse(any(x["accepted"] for x in row["starts"]))
            encode(row)

    def test_free_training_projection_is_not_a_test_bound(self):
        # Each training frequency has small independent measurement error.
        y = self.q.copy()
        y[:100, 1:] *= 1.+.01*np.cos(np.arange(1, 11))
        m = fit(self.p[:100], y[:100], self.period, models=["RCR"])
        rows = m.report["models"]
        self.assertLess(rows["free"]["train_sse"], rows["RCR"]["train_sse"])
        test = m.predict(self.p[100:])
        errors = {k: np.linalg.norm(a-y[100:]) for k, a in test.items()}
        self.assertLess(errors["RCR"], errors["free"])

    def test_leakage_on_sample_boundary_and_lock_tamper(self):
        part = beats.Partition.checked(np.arange(41)*300, 12001)
        t = np.arange(part.total)*.001
        p = 80+8*np.sin(2*np.pi*t/.3)
        q = {ch: beats.state_flow(p, 18., 62., .0012) for ch in CHANNELS}
        a, _ = sample_locks(p, q, part)
        for y in q.values():
            y[part.cut:] = np.nan
        b, _ = sample_locks(p, q, part)
        self.assertTrue(all(v["predictions"] for v in compare_locks(a, b).values()))
        b[CHANNELS[0]].predictions["R"] = self.q
        with self.assertRaises(Unavailable):
            compare_locks(a, b)


@unittest.skipUnless(HAVE, "requires NumPy and SciPy")
class Decisions(unittest.TestCase):
    def test_fixture(self):
        e = row_test()["errors"]
        np.testing.assert_allclose([100*e[k] for k in ("paired", "shuffle", "phase", "template")],
                                   [0., 1.538, 137.504, 1.100], rtol=0, atol=.0005)

    def test_constant_hides_impossible_dynamic_prediction(self):
        p, q, T = example("high")
        y = q[CHANNELS[0]]
        constant = np.repeat(y[:100].mean(axis=0, keepdims=True), 100, axis=0)
        out = score(constant, y[100:], constant[0], np.ones(10, bool))["values"]
        for k in ("S_c", "S_delta", "S_T", "gain"):
            self.assertAlmostEqual(out[k], 0., places=12)

    def test_ties_missing_and_equal_weight(self):
        self.assertEqual(direction({"RCR": 1., "R": 2., "free": 1.})["D"], 0.)
        self.assertFalse(direction({"RCR": 1., "R": 2., "free": 1.})["strict"])
        self.assertTrue(direction({"RCR": 1., "R": 2., "free": 1.})["engineering"])
        self.assertIsNone(direction({"RCR": .5})["D"])
        self.assertIsNone(gather({CHANNELS[0]: {}})["direction"]["engineering"])
        results = {c: {k: {"values": {"E": v}} for k in ("R", "free", "RCR")}
                   for c, v in zip(CHANNELS, (.9, .1), strict=True)}
        self.assertEqual(gather(results)["values"]["R"]["E"], .5)

    def test_missing_one_column(self):
        p, q, T = example("high")
        del q[CHANNELS[1]]
        r, _ = analyze_spectra(p, q, T, models=["RCR"], intervals=False)
        self.assertIsNone(r["equal"]["direction"]["D"])
        self.assertEqual(r["channels"][CHANNELS[1]]["status"], "INVALID")

    def test_zero_test_energy(self):
        x = np.zeros((100, 11), complex)
        s = score(x, x, x[0], np.ones(10, bool))
        self.assertIsNone(s["values"]["E"])
        self.assertIsNone(s["values"]["gain"])
        self.assertIn("S_delta", s["missing"])
        encode(s)

    def test_bootstrap_against_raw_resample(self):
        p, q, T = example("high")
        y = q[CHANNELS[1]]
        m = fit(p[:100], y[:100]*1.03, T, models=["RCR"])
        e = Evaluation(m, m.predict(p[100:]), y[100:])
        ids = np.arange(74, 174) % 97
        out = resample_stats(e, ids[None, :])
        s = score(e.predictions["RCR"][ids], e.y[ids], m.template, m.mask)["values"]
        self.assertAlmostEqual(out["S_c"][0], s["S_c"], places=12)
        self.assertAlmostEqual(out["RCR"][0], s["E"], places=12)

    def test_negative_controls_and_weak_variation(self):
        for label, expect in (("low", None), ("high", True), ("independent", False)):
            r, _ = analyze_spectra(*example(label), intervals=False, models=["RCR"])
            self.assertIs(r["equal"]["tracking"], expect)
            self.assertTrue(all(all(x.values()) for x in r["leakage"].values()))
            encode(r)

    def test_block_permutations_keep_tail(self):
        for idx in pairing(101)[2]:
            np.testing.assert_array_equal(np.sort(idx), np.arange(101))


if __name__ == "__main__":
    unittest.main()
