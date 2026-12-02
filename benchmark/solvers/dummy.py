"""Floor baseline: the same expected fire count for every cell and every
day, the mean count of the training rows (predicts its log).

Its daily top-K capture is K / n_cells, its average precision the fire
rate, its Poisson log-likelihood that of the best constant. Any real model
should beat it. Keep one such floor in every competition.
"""

import numpy as np
from sklearn.dummy import DummyRegressor

from benchmark_utils.base_solver import CompetSolver


class Solver(CompetSolver):

    name = "Dummy"

    requirements = ["scikit-learn"]

    def get_model(self, meta):
        return DummyRegressor(strategy="constant", constant=0.)

    def fit(self, model, X_train, y_train):
        model.set_params(constant=np.log(y_train.mean()))
        model.fit(X_train, y_train)
