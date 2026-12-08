# V2: corporate bond and issuer-vulnerable credit-linked note

These deterministic USD examples are synthetic contractual alternatives to the V1 fixture, not cash-flow legal conventions for real securities. Coupons are fixed. Recovery is immediate, at the specified share of par (or of the written-down claim for the stated simultaneous default rule), and carries no accrued coupon. Times are idealized year fractions. The named settlement rule must come from the contract before applying a model to real terms.

## Corporate bond

A fixed-coupon senior bullet bond on one issuer pays semiannual coupons and principal at maturity conditional on survival, or contractual recovery of par at issuer default. The mark is N[c·A+D(T)S_I(T)+R_I·B_I], where A sums the discounted survival-weighted coupons and B_I integrates discounted issuer-default density. A coupon frequency can be configured when maturity is a whole number of periods. At zero issuer hazard the mark reduces to a risk-free fixed-coupon bond. The five-year USD 1m example at a 4.50% coupon prices to **USD 1,026,533.03**, matching separately integrated cash flows. Issuer and reference need not be the same in a portfolio; this standalone instrument has no reference name.

## Vulnerable note: competing first events

Use marginal instantaneous default hazards λ_I and λ_R, with a deterministic common-shock intensity γ satisfying 0 ≤ γ ≤ min(λ_I,λ_R) pointwise. Construct independent clocks I-only, R-only and common of intensities λ_I−γ, λ_R−γ and γ. Marginal issuer/reference times are their respective idiosyncratic minima with the common clock, so they retain hazards λ_I and λ_R. Both survive through t precisely when all three clocks survive; by independence this has survival S_joint(t)=exp[−∫₀ᵗ(λ_I+λ_R−γ)(u)du]. Intensities are piecewise constant and may change at distinct knots. The common-clock mechanism allows positive probability of a simultaneous first event; γ=0 is the labeled independence baseline.

The note earns its full quarterly coupon only if both names are alive at the payment date. It terminates on the first of the three events, with exactly one recovery:
- issuer-only: R_I of original principal;
- reference-only: R_R of original principal, paid by the surviving issuer;
- common: either R_I of original principal (issuer-priority) or R_I × R_R (reference write-down then recovery on the surviving claim).

The default-density contribution of cause j at t is λ_j(t)·S_joint(t), so integrating it against D(t) and its settlement amount gives the associated PV. Summing the three cause integrals at zero discount plus joint survival equals 1; a simultaneous event cannot be double counted. At zero issuer hazard, the pointwise constraint forces γ=0 and the method reduces to the V1 reference-only CLN. Holding both marginal hazards fixed, increasing γ decreases the hazard for the union event and raises joint survival. A higher resulting note mark in this fixture is therefore not a claim that dependence generally improves portfolio credit risk.

| Five-year CLN at a 5.10% coupon on USD 1m | Mark | Common first-event probability |
|---|---:|---:|
| No issuer default (V1-style) | 1,037,865.96 | 0% |
| Independent issuer and reference | 1,005,274.84 | 0% |
| Same marginals, common clock; issuer priority | 1,015,988.94 | 1.9600% |
| Same marginals/common clock; reference written down first | 1,012,218.70 | 1.9600% |

The two common-event settlement rules differ by **USD 3,770.23**. Their coupon/principal PV and non-common default legs are identical; the entire difference is principal × discounted common-event probability × [R_I−R_I·R_R]. The audit verifies this identity, a flat-rate competing-clock closed form, direct quadrature of each piecewise cause leg, and the mass and nested-model limits. The alternative dependency parameter is scenario-specified, not identified by marginal CDS curves or estimated from data. No counterparty modeling, dynamic contagion, insolvency waterfall, settlement lag, liquidity, or executable trading inference is made.

Regenerate `results/v2_credit_instruments.json` with `python -B python/v2_credit_instruments.py results/v2_credit_instruments.json`.
