"""Uniform SI tube, passive outlets and an explicit conversion boundary. Standard library only."""
from dataclasses import dataclass
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "examples/r3/study.json"
MMHG = 133.322387415
ML = 1e-6
MM = 1e-3
UNITS = {"mm": MM, "mm2": MM**2, "cm2": 1e-4, "mmHg": MMHG, "mL/s": ML,
         "mmHg s/mL": MMHG/ML, "mL/mmHg": ML/MMHG, "kPa": 1000., "mPa s": 1e-3,
         "mL": ML, "ms": .001}


def require(condition, why):
    if not condition:
        raise ValueError(why)


def finite(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def convert(value, unit, *, from_si=False):
    require(unit in UNITS and finite(value), "invalid unit or magnitude")
    scale = UNITS[unit]
    result = value / scale if from_si else value * scale
    require(finite(result), "unit conversion overflow")
    return result


def protocol():
    data = json.loads(CONFIG.read_text(encoding="utf-8"))
    require(data["schema"] == "healthhub.r3.protocol.v1" and
            data["units"] == dict(Pa_per_mmHg=MMHG, m3_per_mL=ML, m_per_mm=MM),
            "unexpected unit contract")
    return data


@dataclass(frozen=True)
class Tube:
    length: float
    radius: float
    thickness: float
    density: float
    viscosity: float
    zeta: float
    modulus: float
    pd: float = 0.
    pe: float = 0.

    def __post_init__(self):
        require(all(finite(x) for x in vars(self).values()) and self.viscosity >= 0 and
                min(self.length, self.radius, self.thickness, self.density, self.zeta, self.modulus) > 0,
                "invalid tube")
        require(finite(self.cd) and self.cd > 0 and self.ad > 0, "invalid derived properties")

    @property
    def ad(self):
        return math.pi*self.radius**2

    @property
    def pref(self):
        return self.pd + self.pe

    @property
    def beta(self):
        return (4/3)*math.sqrt(math.pi)*self.modulus*self.thickness

    @property
    def cd(self):
        return math.sqrt(self.beta / (2*self.density*math.sqrt(self.ad)))

    @property
    def zc(self):
        return self.density*self.cd/self.ad

    @property
    def drag(self):
        return 2*math.pi*(self.zeta+2)*self.viscosity/self.density

    @property
    def resistance(self):
        """Static linearization at rest, Pe+Pd."""
        return self.density*self.drag*self.length/self.ad**2

    def area(self, pressure):
        f = 1 + (pressure-self.pref)/(2*self.density*self.cd**2)
        require(finite(f) and f > 0, "non-positive wall-law radius")
        return self.ad*f*f

    def pressure(self, area):
        require(finite(area) and area > 0, "non-positive area")
        return self.pref + 2*self.density*self.cd**2*(math.sqrt(area/self.ad)-1)

    def speed(self, area):
        require(finite(area) and area > 0, "non-positive area")
        return self.cd*(area/self.ad)**.25

    def pressure_downstream(self, pin, flow):
        """Exact steady subcritical momentum integral. Positive Q, continuous branch."""
        require(finite(flow) and flow >= 0, "forward flow required")
        a = self.area(pin)
        require(flow/a < self.speed(a), "not subcritical")
        if self.drag*flow == 0:
            return pin
        critical = (flow/(a*self.speed(a)))**.8

        def residual(ratio):
            log_r = math.log(ratio)
            return (a*self.speed(a))**2*math.expm1(2.5*log_r)/2.5 - flow**2*log_r + (
                self.drag*flow*self.length)

        lo, hi = critical, 1.
        require(residual(lo) < 0, "steady solution reaches sonic point")
        for _ in range(65):
            mid = (lo+hi)/2
            if residual(mid) > 0:
                hi = mid
            else:
                lo = mid
        return self.pressure(a*(lo+hi)/2)


@dataclass(frozen=True)
class Load:
    kind: str
    rp: float = 0.
    rd: float = 0.
    cap: float = 0.
    pv: float = 0.

    def __post_init__(self):
        require(self.kind in ("absorb", "resistor", "rcr") and
                all(finite(x) for x in (self.rp, self.rd, self.cap, self.pv)),
                "unknown or non-finite boundary")
        if self.kind == "rcr":
            require(min(self.rp, self.rd, self.cap) > 0, "non-positive RCR")
        else:
            require(self.cap == self.rd == 0 and
                    ((self.kind == "absorb" and self.rp == self.pv == 0) or
                     (self.kind == "resistor" and self.rp > 0)), "invalid terminal")

    @classmethod
    def lab_units(cls, rp, rd, cap, pv):
        return cls("rcr", convert(rp, "mmHg s/mL"), convert(rd, "mmHg s/mL"),
                   convert(cap, "mL/mmHg"), convert(pv, "mmHg"))


def tube_from(cfg, *, viscosity=None):
    if "c_d_m_s" in cfg:
        modulus = 1.5*cfg["rho"]*cfg["rd_m"]*cfg["c_d_m_s"]**2/cfg["h_m"]
        pd, pe = (convert(cfg[k+"_mmHg"], "mmHg") for k in ("pd", "pe"))
    else:
        modulus = cfg["E_Pa"]
        pd, pe = cfg["pd_Pa"], cfg["pe_Pa"]
    return Tube(cfg["L_m"], cfg["rd_m"], cfg["h_m"], cfg["rho"],
                cfg["mu_Pa_s"] if viscosity is None else viscosity, cfg["zeta"], modulus, pd, pe)


def renal_load(cfg, tube, *, match=False):
    base = Load.lab_units(cfg["Rp"], cfg["Rd"], cfg["C"], cfg["pv_mmHg"])
    if not match:
        return base
    q = convert(cfg["mean_q_ml_s"], "mL/s")
    pin = base.pv + q*(base.rp+base.rd)
    drop = pin-tube.pressure_downstream(pin, q)
    return Load("rcr", base.rp-drop/q, base.rd, base.cap, base.pv)
