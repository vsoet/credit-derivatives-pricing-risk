"""Synthetic bonds and issuer-vulnerable CLNs; time in years, rates in decimals."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from math import exp, expm1, fsum, isfinite
from pathlib import Path
from sys import argv

from cds import StepCurve, cds_legs, quarterly
from cln_hedge import note_legs
from validate import quadrature


def _coupon_dates(maturity: float, payments_per_year: int) -> tuple[float, ...]:
    if not isinstance(payments_per_year, int) or payments_per_year < 1:
        raise ValueError("Coupon frequency must be a positive integer.")
    if not isfinite(maturity) or maturity <= 0 or not (float(maturity)*payments_per_year).is_integer():
        raise ValueError("A synthetic maturity must be a whole number of coupon periods.")
    return tuple(i/payments_per_year for i in range(1,int(maturity*payments_per_year)+1))


def _recovery(r: float) -> None:
    if not isfinite(r) or not 0 <= r <= 1:
        raise ValueError("Recovery must belong to [0,1].")


@dataclass(frozen=True)
class CreditLegs:
    scheduled_annuity: float
    survival_principal: float
    discounted_default_by_cause: dict[str, float]
    recoveries: dict[str, float]

    def recovery_pv(self) -> float:
        return fsum(self.recoveries[k]*x for k,x in self.discounted_default_by_cause.items())

    def pv(self, coupon: float, principal: float = 1.) -> float:
        if not isfinite(coupon) or coupon < 0 or not isfinite(principal) or principal <= 0:
            raise ValueError("Coupon must be nonnegative and principal strictly positive.")
        return principal*(coupon*self.scheduled_annuity+self.survival_principal+self.recovery_pv())

    def par_coupon(self) -> float:
        return (1-self.survival_principal-self.recovery_pv())/self.scheduled_annuity


def corporate_bond(maturity: float, rate: StepCurve, issuer: StepCurve,
                   recovery: float, *, payments_per_year: int = 2) -> CreditLegs:
    """Senior fixed coupon bullet bond; recovery of par immediately on issuer default."""
    _recovery(recovery)
    legs = cds_legs(_coupon_dates(maturity,payments_per_year),rate,issuer)
    principal = rate.factor(maturity)*issuer.factor(maturity)
    return CreditLegs(legs.scheduled_annuity,principal,{"issuer":legs.discounted_default},
                      {"issuer":recovery})


def vulnerable_cln(maturity: float, rate: StepCurve, issuer: StepCurve, reference: StepCurve,
                   issuer_recovery: float, reference_recovery: float, *,
                   common: StepCurve | None = None,
                   tie: str = "issuer_priority") -> CreditLegs:
    """First event CLN with specified marginal issuer and reference intensities.

    Construct independent issuer-only, reference-only and common clocks whose
    rates are issuer-common, reference-common and common. The two marginal
    default times are the minima of their idiosyncratic and common clocks.
    No accrued note coupon is paid; only one recovery is paid on termination.
    """
    _recovery(issuer_recovery)
    _recovery(reference_recovery)
    if tie == "issuer_priority":
        common_recovery = issuer_recovery
    elif tie == "reference_write_down_then_issuer_recovery":
        common_recovery = issuer_recovery*reference_recovery
    else:
        raise ValueError("Unknown simultaneous-event recovery convention.")
    dates = quarterly(maturity)
    if common is None:
        common = StepCurve((maturity,),(0.,))
    curves = (rate,issuer,reference,common)
    if any(c.nodes[-1]<maturity for c in curves):
        raise ValueError("All curves must cover maturity.")
    if any(x < 0 for c in curves[1:] for x in c.levels):
        raise ValueError("Hazards must be nonnegative.")
    knots = tuple(sorted({maturity,*(t for c in curves for t in c.nodes if t<maturity)}))
    intensities = []
    for right in knots:
        i,r,c = issuer.value(right),reference.value(right),common.value(right)
        if c>min(i,r):
            raise ValueError("Common intensity exceeds a marginal intensity.")
        intensities.append((i-c,r-c,c))
    total = StepCurve(knots,tuple(fsum(x) for x in intensities))
    component_integrals = [[],[],[]]
    for left,right,lam in zip((0.,)+knots,knots,intensities):
        dt = right-left
        k = rate.value(right)+fsum(lam)
        area = dt if k==0 else -expm1(-k*dt)/k
        factor = rate.factor(left)*total.factor(left)*area
        for bucket,x in zip(component_integrals,lam):
            bucket.append(factor*x)
    causes = ("issuer_only","reference_only","common")
    survives = rate.factor(maturity)*total.factor(maturity)
    a0 = fsum((t-s)*rate.factor(t)*total.factor(t) for s,t in zip((0.,)+dates,dates))
    return CreditLegs(a0,survives,dict(zip(causes,map(fsum,component_integrals))),
                      dict(zip(causes,(issuer_recovery,reference_recovery,common_recovery))))


def _independent_vulnerable_quadrature(t,rate,issuer,ref,common,coupon,recoveries):
    """Direct cause-time integration, not a total-hazard inputs transformation."""
    from numpy.polynomial.legendre import leggauss
    roots,weights = leggauss(16)
    times = quarterly(t)
    knots = sorted({0.,t,*(u for c in (rate,issuer,ref,common) for u in c.nodes if u<t)})
    def integrated(curve,u):
        return fsum(x*max(0.,min(u,b)-a)
                    for a,b,x in zip((0.,)+curve.nodes[:-1],curve.nodes,curve.levels))
    def discount_joint(u):
        return exp(-integrated(rate,u)-integrated(issuer,u)-integrated(ref,u)+integrated(common,u))
    ann = fsum((t1-t0)*discount_joint(t1) for t0,t1 in zip((0.,)+times,times))
    contributions = [[],[],[]]
    for a,b in zip(knots,knots[1:]):
        for x,w in zip(roots,weights):
            p = (a+b)/2+(b-a)/2*x
            c = common.value(p)
            densities = (issuer.value(p)-c,ref.value(p)-c,c)
            for bucket,d in zip(contributions,densities):
                bucket.append(w*(b-a)/2*discount_joint(p)*d)
    default = [fsum(bucket) for bucket in contributions]
    term = discount_joint(t)
    return coupon*ann+term+fsum(r*p for r,p in zip(recoveries,default)),default


def audit():
    t = 5.
    coupon = .051
    bond_coupon = .045
    n = 1_000_000.
    issuer_rec,ref_rec = .35,.4
    rate = StepCurve((1.,3.25,5.),(.025,.031,.036))
    issuer = StepCurve((1.5,3.,5.),(.006,.010,.017))
    ref = StepCurve((.75,3.5,5.),(.011,.018,.023))
    common = StepCurve((2.,4.,5.),(.0025,.0045,.007))
    nohaz = StepCurve((5.,),(0.,))
    zero_rate = nohaz
    labels = {
        "reference_only": (nohaz,nohaz,"issuer_priority"),
        "independent_issuer_and_reference": (issuer,nohaz,"issuer_priority"),
        "dependent_issuer_priority": (issuer,common,"issuer_priority"),
        "dependent_reference_write_down_first": (issuer,common,"reference_write_down_then_issuer_recovery"),
    }
    cases = {}
    quad_errors = []
    mass_errors = []
    for key,(ih,c,tie) in labels.items():
        legs = vulnerable_cln(t,rate,ih,ref,issuer_rec,ref_rec,common=c,tie=tie)
        undiscounted = vulnerable_cln(t,zero_rate,ih,ref,issuer_rec,ref_rec,common=c,tie=tie)
        residual = abs(undiscounted.survival_principal+
                       sum(undiscounted.discounted_default_by_cause.values())-1.)
        mass_errors.append(residual)
        qv,qb = _independent_vulnerable_quadrature(t,rate,ih,ref,c,coupon,legs.recoveries.values())
        err = abs(qv-legs.pv(coupon))
        quad_errors.append(err)
        cases[key] = dict(**asdict(legs),pv_usd=legs.pv(coupon,n),par_coupon=legs.par_coupon(),
                          undiscounted_event_probability=undiscounted.discounted_default_by_cause,
                          joint_survival_probability=undiscounted.survival_principal,
                          independent_pv_error_per_dollar=err,
                          independent_cause_max_error=max(abs(a-b) for a,b in
                              zip(legs.discounted_default_by_cause.values(),qb)))
    bond = corporate_bond(t,rate,issuer,issuer_rec)
    bd = _coupon_dates(t,2)
    a0,_,b = quadrature(bd,issuer.nodes,issuer.levels,rate.nodes,rate.levels)
    bond_ref = float(bond_coupon*a0+rate.factor(t)*issuer.factor(t)+issuer_rec*b)
    # Closed form benchmark uses distinct flat curves and nonzero common hazard.
    flat_rate,flat_i,flat_r,flat_c = .03,.014,.022,.004
    flat = vulnerable_cln(t,StepCurve((t,),(flat_rate,)),StepCurve((t,),(flat_i,)),
                          StepCurve((t,),(flat_r,)),issuer_rec,ref_rec,common=StepCurve((t,),(flat_c,)))
    k = flat_rate+flat_i+flat_r-flat_c
    flat_expected = (coupon*.25*fsum(exp(-k*j/4) for j in range(1,int(4*t)+1))
                     + exp(-k*t)
                     +(issuer_rec*(flat_i-flat_c)+ref_rec*(flat_r-flat_c)+issuer_rec*flat_c)
                      * (-expm1(-k*t))/k)
    reduction = abs(cases["reference_only"]["pv_usd"]/n-note_legs(t,rate,ref).pv(coupon,ref_rec))
    tie_difference = cases["dependent_issuer_priority"]["pv_usd"]-cases["dependent_reference_write_down_first"]["pv_usd"]
    tie_identity = n*cases["dependent_issuer_priority"]["discounted_default_by_cause"]["common"] * (
        issuer_rec-issuer_rec*ref_rec)
    checks = dict(
        v1_riskfree_issuer_limit=reduction<1e-13,
        independent_bond_quadrature=abs(bond.pv(bond_coupon)-bond_ref)<1e-13,
        competing_clocks_joint_flat_closed_form=abs(flat.pv(coupon)-flat_expected)<1e-13,
        independent_piecewise_cln_quadrature=max(quad_errors)<1e-13,
        independent_piecewise_cause_integrals=max(x["independent_cause_max_error"] for x in cases.values())<1e-13,
        no_double_counting_probability_mass=max(mass_errors)<1e-13,
        independence_has_zero_tie=cases["independent_issuer_and_reference"]["discounted_default_by_cause"]["common"]==0.,
        tie_only_changes_common_leg=abs(tie_difference-tie_identity)<1e-7,
    )
    return dict(scope="Synthetic deterministic USD marks; recovery of par, no accrued coupon on default.",
                principal_usd=n,maturity_years=t,
                fixture={"rate_nodes_year":rate.nodes,"rates_decimal":rate.levels,
                         "issuer_nodes_year":issuer.nodes,"issuer_hazard_decimal":issuer.levels,
                         "reference_nodes_year":ref.nodes,"reference_hazard_decimal":ref.levels,
                         "common_nodes_year":common.nodes,"common_hazard_decimal":common.levels,
                         "issuer_recovery":issuer_rec,"reference_recovery":ref_rec},
                corporate_bond=dict(**asdict(bond),coupon=bond_coupon,pv_usd=bond.pv(bond_coupon,n),
                                    independent_pv_error_per_dollar=abs(bond.pv(bond_coupon)-bond_ref)),
                cln_coupon=coupon,cln_cases=cases,tie_rule_difference_usd=tie_difference,
                gates={k:bool(x) for k,x in checks.items()})


if __name__=="__main__":
    report = audit()
    if not all(report["gates"].values()):
        raise SystemExit(f"Instrument gates failed: {report['gates']}")
    payload = json.dumps(report,indent=2,allow_nan=False)+"\n"
    if len(argv)==2:
        Path(argv[1]).write_text(payload,encoding="utf-8")
    else:
        print(payload,end="")
