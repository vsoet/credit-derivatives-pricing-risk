"""Evaluate the study's synthetic CVA curve at one specified correlation."""
import argparse
import json
from wwr import Curve, DAYS, Model

p=argparse.ArgumentParser(description=__doc__)
p.add_argument("--rho",type=float,required=True)
p.add_argument("--copula",choices=("gaussian","student_t"),default="gaussian")
p.add_argument("--settlement-days",type=int,default=10)
args=p.parse_args()
try:
    m=Model(Curve(),args.rho,args.copula,args.settlement_days/DAYS,outer=96,inner=24)
except ValueError as e:
    p.error(str(e))
print(json.dumps(m.record(),indent=2,allow_nan=False))
