import math
import unittest
from v2_common_closeout import audit, claim, daily_masses, run_book, HORIZON, YEAR_DAYS


class CommonCloseoutTests(unittest.TestCase):
    def test_dealer_marginal_preserved_each_day(self):
        for lam in (0,.0125,.025):
            rows,error=daily_masses(.035,.025,lam)
            self.assertLess(error,1e-15)
            m=math.fsum(w for _,_,_,w in rows)
            self.assertAlmostEqual(m,1-math.exp(-.025*HORIZON/YEAR_DAYS),14)
            share=math.fsum(w for _,_,kind,w in rows if kind=="common")
            direct=lam/(.035+.025-lam)*(1-math.exp(-(.035+.025-lam)*HORIZON/YEAR_DAYS))
            self.assertAlmostEqual(share,direct,14)

    def test_ordered_same_day_event_independent_clock_oracle(self):
        r,d=.035,.025
        rows,_=daily_masses(r,d,0,1)
        ordered=next(w for _,_,k,w in rows if k=="reference_before_same_day")
        # Independent midpoint integration of f_D(t) * F_R(t).
        n=1000
        dt=1/(n*YEAR_DAYS)
        want=math.fsum(dt*d*math.exp(-d*(i+.5)*dt)*(-math.expm1(-r*(i+.5)*dt)) for i in range(n))
        self.assertAlmostEqual(ordered,want,15)

    def test_signed_settlement_and_default_priority(self):
        self.assertEqual(claim(100,2,4,1,.2),0)
        self.assertAlmostEqual(claim(100,2,4,2,.2),60.-2./252)
        self.assertAlmostEqual(claim(-100,4,4,0,.2),-60.+4./252)
        self.assertEqual(claim(100,None,4,0,.2),20.)

    def test_netting_and_no_double_count(self):
        a=audit()
        for row in a["results"]:
            x=row["net_fixed_cash_expected_loss_usd"]
            self.assertLessEqual(x,row["net_no_cash_expected_loss_usd"])
            self.assertLessEqual(row["net_no_cash_expected_loss_usd"],row["separate_no_cash_expected_loss_usd"])
            self.assertAlmostEqual(x,sum(row["net_fixed_cash_by_event_usd"].values()),12)
            if row["common_hazard"]==0:
                self.assertEqual(row["net_fixed_cash_by_event_usd"]["common"],0.)
        control=a["perfect_same_reference_offset_control"]
        self.assertEqual(control["net_no_cash_expected_loss_usd"],0.)
        self.assertGreater(control["separate_no_cash_expected_loss_usd"],0.)

    def test_rejects_invalid_inputs(self):
        with self.assertRaises(ValueError):
            daily_masses(.02,.01,.015)
        with self.assertRaises(ValueError):
            run_book(.01,-1,same_reference=True)
