"""Sample submission: gradient boosting of the fire count with the Poisson
loss (the metric), on the given features plus the season, the only feature
engineering being calendar features from ``date``. It predicts the log of
the expected count, as the metric expects.

``l2_regularization`` is needed: without it, the Newton step of the Poisson
loss (a leaf moves log(lam) by sum(y - lam) / sum(lam)) explodes on small
leaves that hold fires where ``lam`` is tiny, and training diverges.

To submit it, copy this file as ``submission.py`` in a folder and zip the
folder (``tools/create_bundle.py`` ships it as the sample solution).
"""

import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import FunctionTransformer

from benchmark_utils.base_solver import CompetSolver


class LogPoissonHGB(HistGradientBoostingRegressor):
    """Poisson gradient boosting whose ``predict`` is log(lam)."""

    def predict(self, X):
        return np.log(super().predict(X))


def add_calendar(X):
    X = X.copy()
    date = X.pop("date")
    doy = date.dt.day_of_year.to_numpy()
    X["doy_sin"] = np.sin(2 * np.pi * doy / 365.25)
    X["doy_cos"] = np.cos(2 * np.pi * doy / 365.25)
    X["weekday"] = date.dt.day_of_week.to_numpy()
    return X


class Solver(CompetSolver):

    name = "HGB"

    requirements = ["scikit-learn"]

    def get_model(self, meta):
        return make_pipeline(
            FunctionTransformer(add_calendar),
            LogPoissonHGB(
                loss="poisson", l2_regularization=10., max_iter=300,
                learning_rate=0.1, max_leaf_nodes=63,
                early_stopping=True, random_state=0),
        )
