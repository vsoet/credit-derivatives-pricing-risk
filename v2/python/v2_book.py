"""Value a user-supplied USD research book under explicit deterministic curve scenarios."""
from __future__ import annotations

import argparse
import json
from math import fsum, isfinite
from pathlib import Path

from cds import StepCurve, cds_legs, quarterly
from cln_hedge import note_legs
from v2_credit_instruments import corporate_bond, vulnerable_cln
from v2_cds_counterparty import unilateral_cds

REQUIRED={"currency","discount","entities","positions"}
OPTIONAL={"scenarios"}


def fields(obj,required,optional=()):
    if not isinstance(obj,dict) or not set(required)<=set(obj) or set(obj)-set(required)-set(optional):
        raise ValueError(f"Expected required keys {sorted(required)}; optional {sorted(optional)}")


def number(value):
    if type(value) not in (int,float) or not isfinite(value):
        raise ValueError("Expected a finite JSON number")
    return float(value)


def curve(obj):
    fields(obj,("nodes_years","levels_annual"))
    return StepCurve(tuple(map(number,obj["nodes_years"])),tuple(map(number,obj["levels_annual"])))


def risk(curves,names):
    if set(names)-set(curves):
        raise ValueError("Unknown issuer or reference in position/scenario")
    return [curves[n] for n in names]


def position_mark(trade,disc,entities):
    _, amount, T = trade["id"],number(trade["signed_notional"]),number(trade["maturity_years"])
    if T <= 0.:
        raise ValueError("Maturity must be positive")
    kind=trade["kind"]
    base=("id","kind","signed_notional","maturity_years")
    if kind=="risk_free_zcb":
        fields(trade,base)
        return amount*disc.factor(T)
    c=number(trade.get("coupon",0.))
    if c<0:
        raise ValueError("Negative coupon not supported in this book")
    if kind in ("cds","cln"):
        fields(trade,base+("reference","coupon"))
        (ref,)=risk(entities,[trade["reference"]])
        if kind=="cln":
            return note_legs(T,disc,ref[0]).pv(c,ref[1],amount)
        unit=cds_legs(quarterly(T),disc,ref[0]).buyer_pv(c,ref[1])
        return amount*unit
    if kind=="cds_vulnerable_seller":
        fields(trade,base+("reference","dealer","coupon"),("common_shock",))
        if trade["reference"]==trade["dealer"] or amount<=0:
            raise ValueError("Unilateral seller-risk CDS requires bought protection and a distinct dealer")
        ref,dealer=risk(entities,[trade["reference"],trade["dealer"]])
        common=curve(trade["common_shock"]) if "common_shock" in trade else None
        value=unilateral_cds(T,disc,ref[0],dealer[0],c,ref[1],dealer[1],common=common)
        return amount*value["protection_buyer_pv"]
    if kind=="corporate_bond":
        fields(trade,base+("issuer","coupon"),("payments_per_year",))
        (iss,)=risk(entities,[trade["issuer"]])
        frequency=trade.get("payments_per_year",2)
        if type(frequency) is not int or frequency not in (1,2,4,12):
            raise ValueError("Supported corporate coupon frequency: 1, 2, 4, or 12")
        return amount*corporate_bond(T,disc,iss[0],iss[1],payments_per_year=frequency).pv(c)
    if kind=="vulnerable_cln":
        fields(trade,base+("issuer","reference","coupon"),
               ("common_shock","simultaneous_settlement"))
        if trade["issuer"]==trade["reference"]:
            raise ValueError("Vulnerable note requires distinct issuer and reference")
        iss,ref=risk(entities,[trade["issuer"],trade["reference"]])
        common=curve(trade["common_shock"]) if "common_shock" in trade else None
        return amount*vulnerable_cln(T,disc,iss[0],ref[0],iss[1],ref[1],common=common,
                    tie=trade.get("simultaneous_settlement","issuer_priority")).pv(c)
    raise ValueError(f"Unsupported instrument: {kind}")


def value(book):
    fields(book,REQUIRED,OPTIONAL)
    if book["currency"]!="USD":
        raise ValueError("Only USD; FX and mixed-currency netting are unsupported")
    disc=curve(book["discount"])
    entities={}
    for k,v in book["entities"].items():
        fields(v,("hazard","recovery"))
        h,r=curve(v["hazard"]),number(v["recovery"])
        if min(h.levels)<0 or not 0<=r<1:
            raise ValueError("Invalid entity hazard or recovery")
        entities[k]=(h,r)
    trades=book["positions"]
    ids=[t.get("id") for t in trades]
    if not ids or any(type(i) is not str or not i.strip() for i in ids) or len(set(ids))!=len(ids):
        raise ValueError("Position IDs must be nonempty and unique")
    base={t["id"]:position_mark(t,disc,entities) for t in trades}
    scenarios={}
    for s in book.get("scenarios",[]):
        fields(s,("id",),("discount_forward_shocks_bp","hazard_multipliers"))
        label=s["id"]
        if type(label) is not str or not label.strip() or label in scenarios:
            raise ValueError("Scenario IDs must be nonempty and unique")
        raw=s.get("discount_forward_shocks_bp",[0.]*len(disc.levels))
        shocks=tuple(map(number,raw))
        if len(shocks)!=len(disc.levels):
            raise ValueError("Provide one shock per discount forward segment")
        d=StepCurve(disc.nodes,tuple(r+1e-4*b for r,b in zip(disc.levels,shocks)))
        multipliers=s.get("hazard_multipliers",{})
        risk(entities,multipliers)
        hh={}
        for name,(h,recovery) in entities.items():
            m=number(multipliers.get(name,1))
            if m<0:
                raise ValueError("Hazard multiplier cannot be negative")
            hh[name]=(StepCurve(h.nodes,tuple(m*x for x in h.levels)),recovery)
        vals={t["id"]:position_mark(t,d,hh) for t in trades}
        changes={k:vals[k]-p for k,p in base.items()}
        portfolio=fsum(vals.values())
        pnl=portfolio-fsum(base.values())
        if abs(pnl-fsum(changes.values()))>max(1e-7, abs(portfolio)*1e-12):
            raise ArithmeticError("Position scenario changes do not reconcile")
        scenarios[label]=dict(discount_forward_shocks_bp=shocks,hazard_multipliers=multipliers,
                              position_pv=vals,position_pnl=changes,book_pv=portfolio,book_pnl=pnl)
    return dict(schema_version=1,currency="USD",position_pv=base,book_pv=fsum(base.values()),
                scenarios=scenarios,
                conventions="Synthetic time fractions; hazard and forwards are supplied, not forecasts. "
                            "Recovery of par immediately on default. CDS counterparties default-free unless a unilateral seller-risk contract is selected.")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("book",type=Path)
    parser.add_argument("--out",type=Path)
    args=parser.parse_args()
    try:
        payload=json.dumps(value(json.loads(args.book.read_text(encoding="utf-8"))),
                           indent=2,allow_nan=False)+"\n"
    except (TypeError, ValueError, KeyError, ArithmeticError) as exc:
        parser.exit(2,f"Unsupported or invalid book: {exc}\n")
    if args.out:
        with args.out.open("x",encoding="utf-8") as output:
            output.write(payload)
    else:
        print(payload,end="")


if __name__=="__main__":
    main()
