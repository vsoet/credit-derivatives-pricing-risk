"""Explicit dated USD SOFR conventional-spread converter adapter."""
from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path

from isda_usd import advance, business_day, cds_periods, convert, ois_bootstrap
from v2_book import fields, number

CONVENTION="USD_SOFR_HISTORICAL_CONVERTER"


def price(request):
    fields(request,("convention","trade_date","calendar","ois_quotes","contracts"))
    if request["convention"]!=CONVENTION:
        raise ValueError("Unsupported convention; this route does not price synthetic or arbitrary dated contracts")
    trade=date.fromisoformat(request["trade_date"])
    calendar=request["calendar"]
    fields(calendar,("source","coverage_from","coverage_through","holidays"))
    if not isinstance(calendar["source"],str) or not calendar["source"].strip():
        raise ValueError("Holiday-calendar provenance is required")
    start,end=(date.fromisoformat(calendar[k]) for k in ("coverage_from","coverage_through"))
    holiday=frozenset(date.fromisoformat(x) for x in calendar["holidays"])
    if not start<=trade<=end or any(not start<=d<=end for d in holiday):
        raise ValueError("Trade and holiday dates must be within declared calendar coverage")
    if not business_day(trade,holiday):
        raise ValueError("Trade date must be a supplied-calendar business day")
    quotes=[]
    for q in request["ois_quotes"]:
        fields(q,("months","annual_decimal"))
        m=q["months"]
        if type(m) is not int or not 1<=m<=600 or (quotes and m<=quotes[-1][0]):
            raise ValueError("OIS months must be unique strictly increasing integers in [1,600]")
        quotes.append((m,number(q["annual_decimal"])))
    if len(quotes)<2:
        raise ValueError("Provide at least two OIS knots")
    curve=ois_bootstrap(trade,quotes,holiday)
    if curve.dates[-1]>end or curve.dates[0]<start:
        raise ValueError("OIS dates exceed calendar coverage")
    contracts=[]
    ids=set()
    for r in request["contracts"]:
        fields(r,("id","maturity","quote_type","spread_bp","coupon_bp","recovery","notional_usd"))
        ident=r["id"]
        if not isinstance(ident,str) or not ident.strip() or ident in ids:
            raise ValueError("Contract IDs must be unique and nonempty")
        if r["quote_type"]!="CONVENTIONAL_SPREAD_BP":
            raise ValueError("Expected a conventional spread; do not feed par spreads or upfront quotes")
        maturity=date.fromisoformat(r["maturity"])
        _,settle,periods=cds_periods(trade,maturity,holiday)
        final=max(maturity,settle,max(p for _,_,p in periods))
        if min(a for a,_,_ in periods)<start or final>end:
            raise ValueError("CDS schedule exceeds calendar coverage")
        if final>curve.dates[-1]:
            raise ValueError("CDS maturity/payment exceeds the last OIS knot; extrapolation is disabled")
        s,c,rec,n=(number(r[k]) for k in ("spread_bp","coupon_bp","recovery","notional_usd"))
        result=convert(trade,maturity,curve,s/1e4,c/1e4,rec,n,holidays=holiday)
        if abs(result["cash"]+result["accrued"]-n*result["upfront"])>max(1e-8,abs(n)*1e-12):
            raise ArithmeticError("Dated settlement does not reconcile")
        contracts.append(dict(id=ident,maturity=maturity.isoformat(),**result))
        ids.add(ident)
    if not contracts:
        raise ValueError("Provide at least one contract")
    return dict(convention=CONVENTION,currency="USD",trade_date=trade.isoformat(),
                spot_date=advance(trade,2,holiday).isoformat(),calendar_source=calendar["source"],
                discount_last_knot=curve.dates[-1].isoformat(),contracts=contracts,
                scope="Constant hazard per contract; caller-supplied calendar; selected historical USD convention. No real-time coverage claim.")


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("request",type=Path)
    cli.add_argument("--out",type=Path)
    a=cli.parse_args()
    try:
        result=json.dumps(price(json.loads(a.request.read_text(encoding="utf-8"))),
                          indent=2,allow_nan=False)+"\n"
    except (TypeError,ValueError,KeyError,ArithmeticError) as err:
        cli.exit(2,f"Invalid dated request: {err}\n")
    if a.out:
        with a.out.open("x",encoding="utf-8") as stream:
            stream.write(result)
    else:
        print(result,end="")


if __name__=="__main__":
    main()
