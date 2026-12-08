"""Synthetic unilateral protection-seller credit risk for a single CDS.

The baseline is counterparty-risk-free with respect to the protection buyer
and seller, not default-free with respect to the reference entity.
"""
from __future__ import annotations

import json
from functools import lru_cache
from math import exp, expm1, fsum, isfinite
from pathlib import Path
from sys import argv

from cds import StepCurve, cds_legs, quarterly


@lru_cache(None)
def _gauss(n):
    from numpy.polynomial.legendre import leggauss
    x,w=leggauss(n)
    return tuple(float(v) for v in x),tuple(float(v) for v in w)


def _area(k, t):
    return t if k==0 else -expm1(-k*t)/k


def _shift(t, curve):
    """All knots before t vanish; the containing level remains to its next knot."""
    remaining=[(u-t,x) for u,x in zip(curve.nodes,curve.levels) if u>t]
    return StepCurve(tuple(u for u,_ in remaining),tuple(x for _,x in remaining))


def replacement_value(t, dates, rate, reference, coupon, reference_recovery):
    """Signed buyer continuation mark, including unpaid accrual since last coupon."""
    future=tuple(d-t for d in dates if d>t)
    previous=max((0.,*(d for d in dates if d<=t)))
    elapsed=t-previous
    r,h=_shift(t,rate),_shift(t,reference)
    legs=cds_legs(future,r,h)
    df_first=r.factor(future[0])*h.factor(future[0])
    first=cds_legs(future[:1],r,h).discounted_default
    # cds_legs starts its period at t. Restore the elapsed part on both
    # first scheduled and reference-default premiums, but only once.
    annuity=legs.annuity+elapsed*(df_first+first)
    return (1-reference_recovery)*legs.discounted_default-coupon*annuity


def _quad(f,a,b,n=16):
    roots,weights=_gauss(n)
    lo,hi=(a+b)/2,(b-a)/2
    return hi*fsum(w*f(lo+hi*x) for x,w in zip(roots,weights))


def _adaptive(f,a,b,atol,depth=0):
    coarse,fine=_quad(f,a,b,8),_quad(f,a,b,16)
    if abs(fine-coarse)<=max(atol,2e-16):
        return fine
    if depth==23:
        raise ArithmeticError("CDS exposure integral did not reach comparison tolerance.")
    m=(a+b)/2
    return _adaptive(f,a,m,atol/2,depth+1)+_adaptive(f,m,b,atol/2,depth+1)


def unilateral_cds(maturity, rate: StepCurve, reference: StepCurve,
                   dealer: StepCurve, coupon, reference_recovery, dealer_recovery, *,
                   common: StepCurve | None=None,
                   audit_stopped_cashflows=False):
    """Return buyer PV per dollar and unilateral (positive exposure) deductions.

    Reference & dealer are marginal hazards; common is a shared clock. At a
    dealer-only event close out at a risk-free dirty continuation mark. At
    a common event settle the signed reference cash claim at dealer recovery
    on positive amounts. A negative amount is paid in full in either case.
    """
    if not all(isfinite(x) and 0<=x<=1 for x in (reference_recovery,dealer_recovery)):
        raise ValueError("Reference and dealer recoveries must belong to [0,1].")
    if not isfinite(coupon) or coupon<0:
        raise ValueError("Coupon must be nonnegative.")
    coupons=quarterly(maturity)
    if common is None:
        common=StepCurve((maturity,),(0.,))
    curves=(rate,reference,dealer,common)
    if any(c.nodes[-1]<maturity for c in curves):
        raise ValueError("All curves must cover maturity.")
    if any(x<0 for c in curves[1:] for x in c.levels):
        raise ValueError("Hazards must be nonnegative.")
    ends=tuple(sorted({*coupons,*(u for c in curves for u in c.nodes if u<maturity)}))
    for t in ends:
        if common.value(t)>min(reference.value(t),dealer.value(t)):
            raise ValueError("Common hazard exceeds a marginal hazard.")
    def weight(t):
        return exp(-rate.integral(t)-reference.integral(t)-dealer.integral(t)+common.integral(t))
    def riskfree_claim(t):
        previous=max((0.,*(d for d in coupons if d<t)))
        return 1-reference_recovery-coupon*(t-previous)

    @lru_cache(4096)
    def mark(t):
        return replacement_value(t,coupons,rate,reference,coupon,reference_recovery)

    lgd=1-dealer_recovery
    starts=(0.,)+ends
    pure=[]
    simultaneous=[]
    direct=[]
    for a,b in zip(starts,ends):
        common_h=common.value(b)
        dealer_only=dealer.value(b)-common_h
        ref_only=reference.value(b)-common_h
        if lgd and dealer_only:
            pure.append(lgd*dealer_only*_adaptive(lambda t:weight(t)*max(0.,mark(t)),a,b,1e-13))
        if lgd and common_h:
            simultaneous.append(lgd*common_h*_adaptive(lambda t:weight(t)*max(0.,riskfree_claim(t)),a,b,1e-13))
        if audit_stopped_cashflows:
            # Independently integrate the stopped payouts rather than subtract
            # losses from the reference-only mark. Separate credit-event legs.
            def cashflows(t):
                claim=riskfree_claim(t)
                replacement=mark(t) if dealer_only else 0.
                return weight(t)*(ref_only*claim
                  +common_h*(claim-lgd*max(0.,claim))
                  +dealer_only*(replacement-lgd*max(0.,replacement)))
            direct.append(_adaptive(cashflows,a,b,2e-14))
    legs=cds_legs(coupons,rate,reference)
    clean_contract=(1-reference_recovery)*legs.discounted_default-coupon*legs.annuity
    adj_dealer,adj_common=fsum(pure),fsum(simultaneous)
    result=dict(riskfree_dealer_pv=clean_contract,unilateral_dealer_only=adj_dealer,
                unilateral_common=adj_common,total_adjustment=adj_dealer+adj_common,
                protection_buyer_pv=clean_contract-(adj_dealer+adj_common))
    if audit_stopped_cashflows:
        premiums=coupon*.25*fsum(weight(t) for t in coupons)
        result["stopped_cashflow_pv"]=fsum(direct)-premiums
    return result


def audit():
    t=5.
    c=.012
    lgd_ref=.6
    rr,rd=.4,.35
    rate=StepCurve((.9,3.1,t),(.024,.031,.035))
    reference=StepCurve((1.5,3.4,t),(.017,.021,.028))
    dealer=StepCurve((1.2,4.5,t),(.012,.017,.027))
    common=StepCurve((2.2,4.1,t),(.004,.006,.010))
    zero=StepCurve((t,),(0.,))
    cases={}
    for label,h,g,recovery in (
        ("default_free_dealer",zero,zero,rd),
        ("independent_dealer_and_reference",dealer,zero,rd),
        ("shared_clock_fixed_marginals",dealer,common,rd),
        ("full_dealer_recovery",dealer,common,1.),
    ):
        cases[label]=unilateral_cds(t,rate,reference,h,c,rr,recovery,common=g,
                                   audit_stopped_cashflows=True)
    cases["no_positive_exposure"]=unilateral_cds(t,rate,zero,dealer,c,rr,rd,
                                                audit_stopped_cashflows=True)

    r,h,l,g=.03,.021,.018,.006
    z = lambda x:StepCurve((t,),(x,))
    flat = unilateral_cds(t,z(r),z(h),z(l),0.,rr,rd,common=z(g))
    kr=r+h
    kj=r+h+l-g
    analytic_dealer=(1-rd)*(l-g)*lgd_ref*h*(_area(kj,t)-exp(-kr*t)*_area(kj-kr,t))/kr
    analytic_common=(1-rd)*g*lgd_ref*_area(kj,t)
    oracle=max(abs(flat["unilateral_dealer_only"]-analytic_dealer),
               abs(flat["unilateral_common"]-analytic_common))
    limit=cds_legs(quarterly(t),rate,reference).buyer_pv(c,rr)
    stopped=max(abs(x["protection_buyer_pv"]-x["stopped_cashflow_pv"]) for x in cases.values())
    gates={
        "v1_limit":abs(cases["default_free_dealer"]["protection_buyer_pv"]-limit)<1e-13,
        "zero_loss_given_dealer_default":cases["full_dealer_recovery"]["total_adjustment"]==0.,
        "zero_positive_exposure":cases["no_positive_exposure"]["total_adjustment"]==0.,
        "all_adjustments_nonnegative":all(x["total_adjustment"]>=0 for x in cases.values()),
        "same_reference_only_baseline_for_same_marginal":len({
            x["riskfree_dealer_pv"] for k,x in cases.items() if k!="no_positive_exposure"})==1,
        "stopped_contract_cashflows_reconcile":stopped<2e-12,
        "flat_zero_coupon_closed_form":oracle<1e-13,
    }
    return dict(scope="Research-only unilateral seller credit risk, no collateral/netting or stochastic factors.",
                notional_for_display=1_000_000.,maturity_years=t,contract_coupon=c,
                reference_recovery=rr,dealer_recovery_base=rd,cases=cases,
                flat_zero_coupon={"direct":flat,"analytic_dealer_only":analytic_dealer,
                                  "analytic_common":analytic_common,"max_unit_error":oracle},
                max_stopped_cashflow_unit_error=stopped,gates=gates)


if __name__=="__main__":
    report=audit()
    if not all(report["gates"].values()):
        raise SystemExit(f"Failed counterparty audit: {report['gates']}")
    payload=json.dumps(report,indent=2,allow_nan=False)+"\n"
    if len(argv)==2:
        Path(argv[1]).write_text(payload,encoding="utf-8")
    else:
        print(payload,end="")
