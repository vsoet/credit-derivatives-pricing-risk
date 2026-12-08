from pathlib import Path
import json
s=json.loads(Path("results/summary.json").read_text())
sc=s["scenarios"]; hd=s["hedges"]
keys=["gaussian_0.2","gaussian_0.7","student_t_0.2","student_t_0.7"]
products=["FtD","Equity 0–15%","Mezzanine 15–30%","Senior 30–60%"]
def table(h, rows):
    return "| "+" | ".join(h)+" |\n|"+"---|"*len(h)+"\n"+"\n".join("| "+" | ".join(map(str,r))+" |" for r in rows)
sp=table(["Product","Gaussian .2","Gaussian .7","Student-t .2","Student-t .7"],[
    [p,*[f"{sc[k]['spread_bp'][j]:,.2f}" for k in keys]] for j,p in enumerate(products)])
counts=table(["Scenario","At least one","At least six","Mean count","Lower-tail dependence"],[
    [k,f"{sc[k]['p_at_least_one']:.2%}",f"{sc[k]['p_at_least_six']:.2%}",
     f"{sc[k]['expected_default_count']:.6f}",f"{sc[k]['copula_lower_tail']:.2%}"] for k in keys])
def roots(r,j):
    return ", ".join(f"{x:.4f}" for x in s["gaussian_compound_matches_to_t"][str(r)][j]["roots"]) or "No bracket found"
skew=table(["Product","Gaussian ρ matching t ρ=.2","Gaussian ρ matching t ρ=.7"],[
    [p,roots(.2,j),roots(.7,j)] for j,p in enumerate(products)])
risk=table(["Product","Gaussian Elm CDS bought ($)","Gaussian shocked P&L ($)","t Elm CDS bought ($)","t shocked P&L ($)"],[
    [p,*[v for f in ("gaussian","student_t") for v in (f"{hd[f]['signed_cds_protection_bought_usd'][j]:,.0f}",
         f"{hd[f]['hedged_rho_shock_usd'][j]:+,.2f}")]] for j,p in enumerate(products)])
panel=table(["Fictional name","1y (bp)","3y (bp)","5y (bp)","5y implied PD"],[
    [n,*[f"{x:g}" for x in q],f"{p:.2%}"] for n,q,p in zip(s["names"],s["quotes_bp"],s["pd_5y"])])
num=[]
for k in keys:
    x=sc[k]
    e=[abs(a-b) for a,b in zip(x["spread_bp"],x["monte_carlo"]["spread_bp"])]
    z=[a/b for a,b in zip(e,x["monte_carlo"]["se_bp"])]
    num.append([k,f"{max(e):.3f}",f"{max(z):.2f}",f"{max(abs(a) for a in x['coarse_minus_refined_bp']):.4f}"])
numeric=table(["Scenario","Max absolute MC difference (bp)","Max standardized MC difference (SE)","Max coarse-to-fine difference (bp)"],num)
res=max(max(abs(v) for v in h["bump_plus_one_residual_usd"]) for h in hd.values())
text=f"""# Default dependence in a ten-name synthetic credit basket

Synthetic credit-derivatives research extension. All names, inputs and trades are fictional. The two copulas use exactly the same marginal default curves.

## Five-year fair running spreads

In bp/year on each contract's own outstanding notional. These are running equivalents, not standard coupon/upfront quotes.

{sp}

For this basket, raising ρ makes the first default less likely while making large default clusters more likely. FtD and equity protection get cheaper; mezzanine and senior protection get more expensive. At the same ρ=.2 the t senior spread is {sc['student_t_0.2']['spread_bp'][3]/sc['gaussian_0.2']['spread_bp'][3]:.2f} times the Gaussian spread. These signs are not a universal monotonicity result for arbitrary tranches.

{counts}

The expected count is unchanged: E[N(t)] = sum of the marginal PDs. The parameter ρ is latent-driver correlation, not Pearson correlation of default indicators. For both elliptic copulas, pairwise Kendall rank correlation is 2 asin(ρ)/π. The lower-tail coefficient is a limit as uniform quantiles go to zero; it is not any of the finite-horizon event probabilities in the table.

### Illustrative correlation skew

Invert each t price into a Gaussian **compound** correlation, with unchanged curves. Search ρ from 0 to .95 with a 26-point scan and bracketed root solve. The listed roots are found roots, not a proof of uniqueness. This is not base correlation or market calibration.

{skew}

A single Gaussian ρ cannot exactly reproduce all of the t prices. The tranche-only differences in implied ρ are modest here and do not imply negligible spread risk.

## The single-name hedge breaks under dependence stress

For each row, sell USD 1m of protection on that product at the fair ρ=.2 coupon. Size an Elm 5y CDS protection purchase using a central ±1 bp parallel shock to Elm's 1y/3y/5y quotes with rebootstrap. The central CS01 residual is below a cent; an actual +1 bp move leaves at most USD {res:.2f} across rows. This is a single-name marginal hedge, not a hedge of the other nine names.

Freeze coupons and notionals. At the same valuation time increase ρ to .7, without changing **any** single-name quote, rates or recoveries. These are signed seller P&Ls:

{risk}

The single-name CDS marks do not move, so hedged and unhedged shock P&L are the same. This is a structural gap: a CDS references a marginal, not the joint law. A dependence-sensitive instrument may address that factor, but this study does not test an executable hedge.

## Model and implementation

**Marginals.** Reused the existing single-name hazard bootstrapper unchanged. Curves are piecewise constant through 1y, 3y and 5y; p_i(t)=1−exp(−integral_0^t λ_i(u)du). Discount is flat 3% continuous; recovery is constant 40%. Ten names are equally weighted. No extrapolation or market quote data.

{panel}

**Copulas.** Let Z and ε_i be independent standard normal variables and X_i=√ρ Z+√(1−ρ) ε_i. The Gaussian default event by t is X_i≤Φ⁻¹(p_i(t)). For Student-t, divide every X_i by the **same** √(W/4) with W~χ²₄ independent of the normals, then compare against the univariate t₄ quantile. Conditional on Z and W, defaults are independent with probabilities Φ((√(W/4) t₄⁻¹(p_i)−√ρ Z)/√(1−ρ)). For Gaussian use scale one and Φ⁻¹. Conditioning on Z alone does not remove the t-model's shared scale. The Student-t lower-tail coefficient is 2 t_(ν+1)(−√((ν+1)(1−ρ)/(1+ρ))); Gaussian has zero lower-tail dependence for ρ<1. See [Demarta & McNeil](https://doi.org/10.1111/j.1751-5823.2005.tb00254.x).

**Loss recursion.** Given the factors, start with q_0=1 and update q_k^(i)=(1−p_i^*)q_k^(i−1)+p_i^*q_(k−1)^(i−1). Each default loses 6% of basket notional, so the count grid is exact for these inputs. Integrate the conditional distribution with 64 normal Gauss-Hermite nodes and for t an additional composite 108-point Gauss-Legendre quadrature on the scale density. The omitted χ²₄ upper tail beyond scale 5 is less than 10⁻²⁰. This is the equal-weight, equal-recovery specialization of [Andersen, Sidenius & Basu](https://www.risk.net/derivatives/credit-derivatives/1530334/all-your-hedges-one-basket).

**Cash flows.** For attachment A and detachment D, tranche loss fraction is min(max(L−A,0),D−A)/(D−A). The FtD stops all premium on first default and pays 60% of its contract notional once. Tranche protection pays the incremental loss; premium pays quarterly on remaining notional plus accrued premium on any decrement. Recursive pricing places defaults at subinterval midpoints, with 24 subintervals per quarter in the refined run. Fair spread is discounted protection PV divided by discounted premium annuity.

**Monte Carlo.** 250,000 paths per scenario, with common random numbers across scenarios. Transform the latent samples to marginal uniforms, invert the bootstrapped integrated hazards to get exact default times within 5y, and price event cash flows at those times. The spread estimator is a ratio of leg means with delta-method Monte Carlo intervals. The difference from recursion includes both sampling error and midpoint discretization.

## Validation and reproducibility

{numeric}

Largest bootstrap quote error: {s['max_bootstrap_error_bp']:.2e} bp. Largest error in expected count vs. the sum of marginals: {max(x['max_count_mean_error'] for x in sc.values()):.2e} defaults. Eight checks cover independent enumeration, independent-binomial and FtD identities, loss allocation, bootstrap repricing, time inversion, MC agreement and the hedge breakdown.

With Python {s['python']}, NumPy {s['numpy']}, SciPy {s['scipy']}, from this folder:

    python -m pip install -r requirements.txt
    python -B basket.py --out replay-check --paths 250000
    python -B -m unittest -v

Results are in results/summary.json, results/comparisons.csv and the four expected-loss and count-distribution CSVs. This is a static default-time copula, not a dynamic spread/correlation or recovery process. There is no market calibration, counterparty risk, execution model or live trading.
"""
Path("COPULA_BASKET_REPORT.md").write_text(text,encoding="utf-8")
