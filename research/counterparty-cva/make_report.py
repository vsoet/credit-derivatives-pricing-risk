from pathlib import Path
import json, math
s=json.loads(Path("results/summary.json").read_text())
rows=s["scenarios"]
def one(family,rho,days):
    return next(x for x in rows if (x["copula"],x["rho"],x["settlement_days"])==(family,rho,days))
def table(h,rows):
    return "| "+" | ".join(h)+" |\n|"+"---|"*len(h)+"\n"+"\n".join("| "+" | ".join(map(str,r))+" |" for r in rows)
def header_line(x):
    return [f"{x['rho']:.2f}",f"{x['default_indicator_corr_5y']:.3f}",
            f"{x['cva_live_pv_bp']:.4f}",f"{x['cva_pending_pv_bp']:.4f}",
            f"{x['cva_upfront_bp']:.4f}",f"{x['cva_running_equiv_bp']:.4f}",f"{x['risky_fair_running_bp']:.4f}",
            f"{x['probability_no_full_payment_cond_ref_default']:.2%}"]
cases=table(["Latent ρ","5y default corr.","Live CVA (PV bp)","Pending CVA (PV bp)","Total CVA (PV bp)","Running equiv. (bp/yr)","Risky par (bp/yr)","No full original protection payment given ref default"],[
    header_line(x) for x in rows if x["copula"]=="gaussian" and x["settlement_days"]==10])
more=table(["Latent ρ","Gaussian 0d","Gaussian 10d","Gaussian 30d","Student-t 10d"],[
    [f"{r:.2f}",*[f"{one(f,r,d)['cva_upfront_bp']:.4f}" for f,d in (("gaussian",0),("gaussian",10),("gaussian",30),("student_t",10))]]
    for r in (0.,.2,.7,.95)])
wide=table(["Latent ρ","Baseline CVA (PV bp)","Wider reference CVA (PV bp)"],[
    [f"{x['rho']:.2f}",f"{one('gaussian',x['rho'],10)['cva_upfront_bp']:.4f}",f"{x['cva_upfront_bp']:.4f}"]
    for x in s["wide_reference_at_unchanged_coupon"]])
checks=table(["Gaussian latent ρ","Deterministic CVA (PV bp)","MC CVA (PV bp)","MC SE (PV bp)"],[
    [f"{x['rho']:.2f}",f"{one('gaussian',x['rho'],10)['cva_upfront_bp']:.4f}",f"{x['cva_bp']:.4f}",f"{x['se_bp']:.4f}"]
    for x in s["monte_carlo_checks"].values()])
zero,high=one("gaussian",0.,10),one("gaussian",.7,10)
# Representative reference default halfway through a quarter.
loss=1e6*.6*(.6-.125*high["clean_par_bp"]/10000)
doc=f"""# Uncollateralized CDS: counterparty CVA and wrong-way risk

Synthetic research extension. All entities and numbers are fictional; this is not an institutional valuation, legal closeout opinion, market quote or a regulatory capital calculation. This study is separate from the earlier V1 baseline. The study models **the CDS protection seller's credit risk**, not CLN issuer credit risk or a bilateral netting set.

## Main result

With the reference and dealer's five-year default probabilities fixed at {zero['ref_pd_5y']:.3%} and {zero['dealer_pd_5y']:.3%}, raising Gaussian latent correlation from 0 to 0.7 lifts CVA from **{zero['cva_upfront_bp']:.4f} to {high['cva_upfront_bp']:.4f} bp of notional**, or **USD {zero['cva_usd_per_1m']:,.2f} to {high['cva_usd_per_1m']:,.2f}** for USD 1 million. On the same contract, the chance the original protection claim does not pay in full, conditional on reference default within five years, moves from {zero['probability_no_full_payment_cond_ref_default']:.2%} to {high['probability_no_full_payment_cond_ref_default']:.2%}. This includes seller-first closeout: it does **not** mean the buyer gets zero recovery in those scenarios.

If the reference defaults halfway through a coupon period and the seller fails during the unpaid settlement window, the buyer loses about USD {loss:,.0f} of that particular claim per USD 1 million. That **event loss** is not CVA, which averages discounted losses over all scenarios.

## Correlation sweep

Five-year quarterly CDS, flat continuous 3% discounting, 40% reference and dealer recovery, and a modeled ten-business-day cash settlement window (10/260 year, not an ISDA holiday or auction schedule). Reference marginal uses V1's synthetic 1.00%, 1.50%, 2.00% intensities on [0,1], (1,3], (3,5]; dealer marginal uses constant 2.50%. Buyer is default-free and uncollateralized. Clean par is {zero['clean_par_bp']:.4f} bp/year at this lag.

{cases}

**Units matter.** Upfront CVA is PV loss divided by notional times 10,000. The running-equivalent charge divides CVA at the clean coupon by the clean premium annuity, then expresses it in annual bp. The actual fair running coupon solves clean PV minus coupon-sensitive CVA equal to zero; it is lower for a riskier seller because the buyer is buying weaker protection. The fair-coupon reduction at ρ=.7 is {high['par_spread_reduction_bp']:.4f} bp/year, not the {high['cva_upfront_bp']:.4f} bp upfront charge.

### Settlement convention, tail dependence and spread stress

All entries are upfront PV bp, evaluated at each contract's clean par coupon. Zero lag removes the unpaid-claim branch, not replacement risk. Student-t uses 4 degrees of freedom, the same marginal curves, and matched latent correlation (and hence Kendall rank correlation). Unlike Gaussian ρ=0, Student-t ρ=0 need not imply independence.

{more}

The following separate stress case refits all three reference par quotes after +100 bp while holding the original contracted coupon, dealer curve and recovery fixed. Its CVA is on that unchanged CDS, **not** at the widened contract's new clean par coupon. This is a comparative spread-level stress, not a joint stochastic spread/default model.

{wide}

## Mathematical derivation

Let r be the reference default time, c the seller default time, s the fixed running coupon, L the modeled settlement lag, D(u)=exp(−0.03u), and A(u) the accrued premium year fraction since the previous coupon. The contractual net reference-event claim per unit notional is X_s(u)=0.60−s A(u). Scheduled coupons stop at reference default. For a bivariate Gaussian copula, draw correlated standard normals and map each through Φ then its own inverse default CDF. Conditional on seller default at c, the reference CDF at u is

    H_R(u | c) = Φ((Φ⁻¹(F_R(u)) − ρ Φ⁻¹(F_C(c))) / sqrt(1−ρ²)).

For the t sensitivity, conditional standardized reference latent variable is t_(ν+1), with location ρ z_C and scale sqrt((ν+z_C²)(1−ρ²)/(ν+1)); z_C is the univariate t_ν quantile at F_C(c). The reversed conditioning uses the same copula with marginals swapped. Latent ρ is not default-indicator Pearson correlation; the table computes the latter from the five-year joint CDF.

Define the time-zero discounted conditional future cash flow, **weighted** by the probability of reference survival to c given seller default at c:

    W_s(c) = integral_(c,T] D(u+L) X_s(u) dH_R(u | c)
             − s sum_(t_j>c) Δ_j D(t_j) [1−H_R(t_j | c)].

At seller-first closeout, the replacement mark is this value divided by D(c) and by the conditional probability of reference survival to c. Positive marks receive dealer recovery; negative marks are paid in full. At reference-first settlement the net claim remains exposed until r+L, even if that is just after the CDS maturity date. If the seller fails during the lag, the same recovery fraction applies and the haircut is discounted to scheduled payout. Joint default at exactly the same instant has zero probability under these continuous copulas.

    CVA_live = (1−R_C) integral_0^T [W_s(c)]⁺ f_C(c) dc
    CVA_pending = (1−R_C) integral_0^T D(u+L) [X_s(u)]⁺
                    × [H_C(u+L | u)−H_C(u | u)] f_R(u) du
    risky buyer PV = clean buyer PV − CVA_live − CVA_pending.

The two events are disjoint; reference-first settled claims are not charged again. The clean replacement convention conditions on observing seller default and reference survival. It is a modeling choice, not a claim about a particular negotiated closeout amount. Default dependence can move conditional exposure as well as the chances of which party defaults first. The framework is related to [Brigo & Chourdakis on CDS counterparty risk](https://www.ma.imperial.ac.uk/~dbrigo/CDS_Counterparty_fitchsolutions.pdf), but this implementation is a static copula, not their stochastic-intensity model. It excludes funding, risk margin, netting, collateral, common default atoms, closeout disputes, stochastic recovery, and a separate process for today's credit spreads.

## Numerical verification

All 72 headline values use deterministic quadrature, not Monte Carlo. The closed conditional CDF is integrated by parts on coupon intervals; quadrature is also split at hazard knots and refined near zero. Doubling the outer quadrature and raising the inner order changed the upfront number by at most {s['max_refinement_delta_upfront_bp']:.6f} bp over the sweep. This is an observed refinement error, not a rigorous interval bound.

An independent conditional-density implementation and direct event-order Monte Carlo agree within sampling uncertainty at the displayed Gaussian points. Monte Carlo uses 2 million paired default samples per point, and interpolates the density-based closeout mark within each coupon period rather than across coupon dates.

{checks}

The eight tests cover reconciled V1 clean pricing, independent closed forms, full recovery, zero-lag effects, disjoint event order, independent density integration, quote refitting and the MC/quadrature comparisons.

## Reproduce

From this folder, with Python {s['python']}, NumPy {s['numpy']}, SciPy {s['scipy']}:

    python -m pip install -r requirements.txt
    python -B wwr.py --out replay-check
    python -B point_on_curve.py --rho 0.7 --settlement-days 10
    python -B -m unittest -v

The machine-readable deliverables are results/rho_sweep.csv and results/summary.json. No market data or trade venue is used.
"""
Path("CDS_CVA_WWR_REPORT.md").write_text(doc,encoding="utf-8")
