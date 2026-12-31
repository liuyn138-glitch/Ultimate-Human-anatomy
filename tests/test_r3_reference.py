"""Standard-library checks usable without the production time integrator."""
import cmath
from dataclasses import replace
import math
import unittest

from hh.pulse.physics import MMHG, ML, Load, UNITS, convert, protocol, tube_from, renal_load
from hh.pulse.reference import phasor, transfer, reflection, simple_wave, inviscid, viscous_envelope


class Reference(unittest.TestCase):
    def setUp(self):
        self.config = protocol()
        self.tube = tube_from(self.config["pulse"], viscosity=0.)

    def test_unit_round_trips_and_reciprocals(self):
        for unit in UNITS:
            self.assertAlmostEqual(convert(convert(123.456, unit), unit, from_si=True), 123.456)
        self.assertAlmostEqual(ML*convert(4., "mmHg s/mL")/MMHG, 4.)
        self.assertAlmostEqual(convert(.12, "mL/mmHg")*convert(8., "mmHg s/mL"), .96)
        # The two independently rounded SI routes differ by one binary64 ulp.
        self.assertLessEqual(abs(convert(100., "mm2")-convert(1., "cm2")), math.ulp(1e-4))
        for value, unit in ((True, "ms"), (1., "cm"), (math.nan, "mm"), (math.inf, "kPa")):
            with self.assertRaises(ValueError):
                convert(value, unit)

    def test_reference_areas_and_actual_characteristic(self):
        tube = tube_from(self.config["carotid"])
        self.assertAlmostEqual(tube.area(0.)*1e4, .22038, delta=5e-6)
        self.assertAlmostEqual(tube.area(tube.pd), tube.ad)
        for frac in (.65, 1., 1.4):
            a = frac*tube.ad
            self.assertAlmostEqual(tube.area(tube.pressure(a))/a, 1)
            derivative = (tube.pressure(a*1.000001)-tube.pressure(a*.999999))/(2e-6*a)
            self.assertAlmostEqual(derivative*a/tube.density, tube.speed(a)**2, places=7)
        self.assertAlmostEqual(self.tube.cd, 6.17, places=2)
        self.assertAlmostEqual(replace(tube, pe=100.).pressure(tube.ad), tube.pd+100)

    def test_matched_propagation_is_only_a_delay(self):
        t = self.tube
        for s in (0, .2j, 87j, 1+34j):
            for x in (0., 3., 10.):
                p, q = phasor(t, Load("absorb"), s, x)
                self.assertAlmostEqual(q, cmath.exp(-s*x/t.cd), places=12)
                self.assertAlmostEqual(p/t.zc, q)
                a, b, c = transfer(t, s, x)
                self.assertAlmostEqual(a*a-b*c, 1., places=12)
        self.assertEqual(viscous_envelope(t, 5.), 1.)

    def test_load_return_wave_from_geometric_series(self):
        t = self.tube
        w = 5j
        for factor, gain in ((.5, -1/3), (1., 0.), (3., .5)):
            self.assertAlmostEqual(reflection(t.zc*factor, t.zc), gain)
            p, q = phasor(t, Load("resistor", factor*t.zc), w, 0.)
            r = gain*cmath.exp(-2*w*t.length/t.cd)
            self.assertAlmostEqual(p/t.zc, (1+r)/(1-r), places=12)
            self.assertAlmostEqual(q, 1.)

    def test_exact_simple_wave_linear_limit(self):
        t = self.tube
        def f(x):
            return 1e-10*math.exp(-1e4*(x-.05)**2)
        time = 5./t.cd+.05
        p, q = simple_wave(t, f, time, 5.)
        pl, ql = inviscid(t, f, time, 5.)
        self.assertAlmostEqual(p/pl, 1., delta=1e-6)
        self.assertAlmostEqual(q/ql, 1., delta=1e-8)

    def test_different_dc_limits_and_steady_loss(self):
        r = self.config["renal"]
        tube = tube_from(r)
        raw, adjusted = renal_load(r, tube), renal_load(r, tube, match=True)
        p, q = phasor(tube, raw, 0., 0.)
        self.assertAlmostEqual((p-raw.rp-raw.rd)/tube.resistance, 1., places=10)
        self.assertEqual(q, 1.)
        small = replace(tube, length=1e-12)
        limit = raw.rp+raw.rd/(1+3j*raw.rd*raw.cap)
        self.assertLess(abs(phasor(small, raw, 3j, 0.)[0]/limit-1), 1e-10)
        p0, q0 = 95*MMHG, 7.5*ML
        pout = tube.pressure_downstream(p0, q0)
        self.assertGreater(raw.rp, adjusted.rp)
        self.assertAlmostEqual(pout, adjusted.pv+q0*(adjusted.rp+adjusted.rd))
        self.assertLess(abs((p0-tube.pressure_downstream(p0, q0*.01))/(q0*.01)/tube.resistance-1), 1e-4)

    def test_reject_out_of_scope_inputs(self):
        t = self.tube
        for opts in (dict(density=-1.), dict(length=0), dict(viscosity=math.nan), dict(zeta=False)):
            with self.assertRaises(ValueError):
                replace(t, **opts)
        for bad in (("rcr", 0., 2., .12), ("rcr", 2., 8., -1), ("rcr", math.inf, 2., 1.)):
            with self.assertRaises(ValueError):
                Load(*bad)
        with self.assertRaises(ValueError):
            t.area(-1e9)
        with self.assertRaises(ValueError):
            t.pressure_downstream(0., t.ad*t.cd*2)
        with self.assertRaises(ValueError):
            phasor(t, Load("absorb"), 4j, -1.)
