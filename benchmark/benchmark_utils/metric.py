"""The competition metrics, the single source of truth for the objective and
the scoring program (``tools/create_bundle.py`` ships ``benchmark_utils``
with the scoring program).

The model predicts, for each (cell, day) row, ``eta = log(lam)``: the log
of the expected number of fires ``lam`` starting in the cell that day. The
observed count ``y`` (``n_fires``) is scored as a Poisson draw of mean
``lam``. Any real ``eta`` is a valid prediction.

- ``poisson`` (main metric, ranks the leaderboard): the mean Poisson
  log-likelihood per row,

      poisson = 1/n * sum_i [ y_i eta_i - exp(eta_i) - log(y_i!) ]

  with ``n`` the number of rows, ``y_i`` the fire count of row ``i`` and
  ``eta_i`` its prediction. It is at most 0. Higher is better.
- ``capture`` (ranking metric): the use case is the daily pre-positioning of
  firefighting resources: every day, a fixed number ``K`` of 25 km cells can
  be reinforced. ``capture`` is the share of fire (cell, day) rows (``y`` >
  0) that fall in the ``K`` highest-predicted cells of their day. Ties are
  broken at random in expectation, so a constant prediction scores ``K /
  n_cells`` rather than whatever the row order gives. Higher is better.
- ``ap``: average precision of the predictions for the fire rows (``y`` >
  0) over all (cell, day) rows, a threshold-free summary of how well fire
  rows are ranked across days and cells. Higher is better.

All take ``(y_true, y_pred, day)``: the fire count, the predicted log
expected count and the day of each row. ``capture`` and ``ap`` only use the
order of the predictions; ``poisson`` needs calibrated counts.
"""

import numpy as np
import pandas as pd
from scipy.special import gammaln
from sklearn.metrics import average_precision_score

# Cells that can be reinforced each day (out of 949, about 5.3% of the
# territory).
K = 50


def _check(y_pred):
    y_pred = np.asarray(y_pred, dtype="float64")
    if not np.isfinite(y_pred).all():
        raise ValueError("predictions contain NaN or infinite values")
    return y_pred


def poisson(y_true, y_pred, day=None):
    y = np.asarray(y_true, dtype="float64")
    eta = _check(y_pred)
    return float(np.mean(y * eta - np.exp(eta) - gammaln(y + 1)))


def capture(y_true, y_pred, day, k=K):
    df = pd.DataFrame({"y": np.asarray(y_true) > 0, "s": _check(y_pred),
                       "day": np.asarray(day)})
    n_pos = df["y"].sum()
    if n_pos == 0:
        raise ValueError("no fire in the evaluated rows")
    # Rows of the same day scored strictly higher, and equally.
    n_greater = df.groupby("day")["s"].rank(
        method="min", ascending=False) - 1
    n_equal = df.groupby(["day", "s"])["s"].transform("size")
    share = ((k - n_greater) / n_equal).clip(0, 1)
    return float(share[df["y"]].sum() / n_pos)


def ap(y_true, y_pred, day=None):
    return float(average_precision_score(np.asarray(y_true) > 0,
                                         _check(y_pred)))


METRICS = {"poisson": poisson, "capture": capture, "ap": ap}
