"""Controlled random-matrix shrinkage benchmark; no observed quotes or asset mapping."""
from __future__ import annotations
import argparse
import csv
import json
from pathlib import Path

import numpy as np
from scipy.special import ndtri

METHODS = ("sample", "mp_clip", "ledoit_wolf")
SIZES = (50, 125)
SEED = 80512
N_REPEATS = 12
N_PATHS = 65_536
LGD = 0.60
ATTACH, DETACH = 0.15, 0.30


def truth(n: int) -> tuple[np.ndarray, np.ndarray]:
    """Market + five heterogeneous sectors, with unit unconditional variances."""
    j = np.arange(n)
    sector = j % 5
    # Deliberately distinct sector loadings; some sector eigenvalues may sit in
    # the sample noise bulk. All names carry a positive common market loading.
    market_loading = 0.37 + 0.18 * ((j * 17) % n) / (n - 1)
    sector_loading = np.array([0.12, 0.21, 0.32, 0.43, 0.48])[sector]
    factors = np.column_stack((market_loading, np.eye(5)[sector] * sector_loading[:, None]))
    matrix = factors @ factors.T
    matrix += np.diag(1.0 - np.diag(matrix))
    pd = 0.04 + 0.08 * ((j * 13) % n) / (n - 1)
    return matrix, pd


def corr_of(cov: np.ndarray) -> np.ndarray:
    cov = (cov.T + cov) / 2.0
    d = np.sqrt(np.diag(cov))
    if np.any(~np.isfinite(d)) or np.any(d <= 0):
        raise ValueError("nonpositive or nonfinite variance")
    r = cov / (d[:, None] * d)
    np.fill_diagonal(r, 1.0)
    return r


def sample_input(observations: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Estimate means/variances only on the training window."""
    x = observations - observations.mean(axis=0)
    n_obs = x.shape[0]
    scale = np.sqrt(np.einsum("ij,ij->j", x, x) / n_obs)
    if np.any(scale <= 0.0):
        raise ValueError("constant column")
    x = x / scale
    return x, corr_of(x.T @ x / n_obs)


def mp_clip(sample: np.ndarray, n_obs: int) -> tuple[np.ndarray, dict]:
    """Unit-null MP upper edge; trace-neutral replacement of the entire bulk."""
    n = sample.shape[0]
    edge = (1.0 + np.sqrt(n / (n_obs - 1))) ** 2
    eig, u = np.linalg.eigh(sample)
    bulk = eig <= edge
    clipped = eig.copy()
    if np.any(bulk):
        clipped[bulk] = max(0.0, float(eig[bulk].mean()))
    r = corr_of((u * clipped[None, :]) @ u.T)
    return r, dict(mp_edge=float(edge), mp_bulk_count=int(np.count_nonzero(bulk)),
                   mp_retained_count=int(np.count_nonzero(~bulk)),
                   sample_nullity=int(np.count_nonzero(eig <= 1e-10)))


def lw(x: np.ndarray, sample: np.ndarray) -> tuple[np.ndarray, float]:
    """Ledoit–Wolf shrink to mu*I after column standardization, ML normalization."""
    t, n = x.shape
    mu = float(np.trace(sample) / n)
    target = mu * np.eye(n)
    frob2 = np.sum(sample ** 2)
    delta = np.sum((sample - target) ** 2)
    norm2 = np.einsum("ij,ij->i", x, x)
    beta = (np.mean(norm2 ** 2) - frob2) / t
    w = float(np.clip(beta / delta, 0.0, 1.0)) if delta > 0.0 else 0.0
    return corr_of((1.0 - w) * sample + w * target), w


def root(matrix: np.ndarray) -> np.ndarray:
    """Symmetric root allows identical normals to be reused for every method."""
    eig, u = np.linalg.eigh(matrix)
    if eig[0] < -1e-9:
        raise ValueError("materially indefinite correlation")
    return (u * np.sqrt(np.maximum(eig, 0.0))) @ u.T


def loss_paths(normals: np.ndarray, matrix: np.ndarray, pd: np.ndarray) -> np.ndarray:
    latent = normals @ root(matrix)
    return np.count_nonzero(latent <= ndtri(pd), axis=1)


def payoffs(k: np.ndarray, n: int) -> np.ndarray:
    loss = LGD * k / n
    etl = np.clip((loss - ATTACH) / (DETACH - ATTACH), 0.0, 1.0)
    # LGD 60% and threshold 30%; use integer comparison for strict exceedance.
    return np.column_stack((etl, (2 * k > n).astype(float), loss))


def _record(n: int, window: str, n_obs: int, rep: int, method: str, r: np.ndarray,
            actual: np.ndarray, portfolios: np.ndarray, reference: np.ndarray,
            diagnostics: dict) -> dict:
    mask = ~np.eye(n, dtype=bool)
    npaths = len(portfolios)
    row = dict(names=n, window=window, observations=n_obs, repeat=rep,
               method=method, paths=npaths, **diagnostics)
    row["offdiag_rmse"] = float(np.sqrt(np.mean((r[mask] - actual[mask]) ** 2)))
    row["mean_offdiag"] = float(r[mask].mean())
    row["smallest_eigenvalue"] = float(np.linalg.eigvalsh(r)[0])
    for idx, (metric, multiplier) in enumerate(
            (("senior_etl_bp", 10_000.0), ("p_loss_gt_30_pct", 100.0),
             ("portfolio_el_bp", 10_000.0))):
        y, oracle = portfolios[:, idx], reference[:, idx]
        paired = (y - oracle) * multiplier
        row[metric] = float(np.mean(y) * multiplier)
        row["oracle_" + metric] = float(np.mean(oracle) * multiplier)
        row["signed_error_" + metric] = float(np.mean(paired))
        row["abs_error_" + metric] = abs(row["signed_error_" + metric])
        row["paired_mc_se_" + metric] = float(np.std(paired, ddof=1) / np.sqrt(npaths))
    return row


def run(n_repeats: int = N_REPEATS, paths: int = N_PATHS, seed: int = SEED,
        sizes: tuple[int, ...] = SIZES) -> dict:
    if n_repeats < 2 or paths < 2 or not sizes or any(n not in SIZES for n in sizes):
        raise ValueError("need at least two repeats and paths; name counts 50 or 125")
    rows = []
    for n in sizes:
        r_true, pd = truth(n)
        b_true = root(r_true)
        for i in range(n_repeats):
            rseed = np.random.SeedSequence([seed, n, i])
            rng_train, rng_credit = (np.random.default_rng(q) for q in rseed.spawn(2))
            observations = rng_train.standard_normal((3 * n, n)) @ b_true
            normals = rng_credit.standard_normal((paths, n))
            reference = payoffs(np.count_nonzero(normals @ b_true <= ndtri(pd), axis=1), n)
            for window, t in (("short", round(0.75 * n)), ("long", 3 * n)):
                x, sample = sample_input(observations[:t])
                mp, d = mp_clip(sample, t)
                shrunk, w = lw(x, sample)
                for method, r in zip(METHODS, (sample, mp, shrunk)):
                    pay = payoffs(loss_paths(normals, r, pd), n)
                    rows.append(_record(n, window, t, i + 1, method, r, r_true, pay,
                                        reference, dict(**d, lw_intensity=w)))
    summaries = []
    for n in sizes:
        for window in ("short", "long"):
            group = [r for r in rows if r["names"] == n and r["window"] == window]
            sample_rows = [r for r in group if r["method"] == "sample"]
            for method in METHODS:
                trials = [r for r in group if r["method"] == method]
                out = dict(names=n, window=window, observations=trials[0]["observations"],
                           method=method, repeats=n_repeats)
                keys = ["offdiag_rmse", "mean_offdiag", "mp_retained_count", "lw_intensity",
                        "abs_error_senior_etl_bp", "signed_error_senior_etl_bp",
                        "paired_mc_se_senior_etl_bp", "oracle_senior_etl_bp", "senior_etl_bp",
                        "abs_error_p_loss_gt_30_pct", "signed_error_p_loss_gt_30_pct",
                        "paired_mc_se_p_loss_gt_30_pct", "oracle_p_loss_gt_30_pct",
                        "p_loss_gt_30_pct", "portfolio_el_bp"]
                out.update({"mean_"+k: float(np.mean([r[k] for r in trials])) for k in keys})
                for k in ("offdiag_rmse", "abs_error_senior_etl_bp", "abs_error_p_loss_gt_30_pct"):
                    improvements = np.array([a[k] - b[k] for a, b in zip(sample_rows, trials)])
                    out["mean_improvement_vs_sample_" + k] = float(improvements.mean())
                    out["repeat_se_improvement_vs_sample_" + k] = float(
                        improvements.std(ddof=1) / np.sqrt(n_repeats))
                    out["repeats_beating_sample_" + k] = int(np.count_nonzero(improvements > 0))
                summaries.append(out)
    return dict(settings=dict(seed=seed, name_counts=list(sizes), repeats=n_repeats,
                              credit_paths_per_repeat=paths, lgd=LGD,
                              oracle="known Gaussian latent correlation",
                              pd_min=.04, pd_max=.12, pd_mean=.08,
                              attach=ATTACH, detach=DETACH,
                              units=dict(senior_etl_bp="bp of tranche notional",
                                         p_loss_gt_30_pct="percent probability",
                                         portfolio_el_bp="bp of pool notional")),
                summary=summaries, trials=rows)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repeats", type=int, default=N_REPEATS)
    p.add_argument("--paths", type=int, default=N_PATHS)
    p.add_argument("--seed", type=int, default=SEED)
    p.add_argument("--out", type=Path, default=Path("."))
    args = p.parse_args()
    output = run(args.repeats, args.paths, args.seed)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "shrinkage_results.json").write_bytes(
        (json.dumps(output, indent=2, allow_nan=False) + "\n").encode("utf-8"))
    rows=output["trials"]
    with (args.out / "shrinkage_results.csv").open("w", encoding="utf-8", newline="") as f:
        writer=csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
