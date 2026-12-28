"""Siete modelos de pronóstico, del más simple al más complejo. Materia: 3_Pronostico."""

from __future__ import annotations

import warnings

import numpy as np
from statsmodels.tools.sm_exceptions import ConvergenceWarning
from statsmodels.tsa.holtwinters import ExponentialSmoothing, Holt, SimpleExpSmoothing
from statsmodels.tsa.statespace.sarimax import SARIMAX

SARIMA = "SARIMA(1,0,0)(0,1,0,52)"
MODELOS = ("Ingenuo simple", "Deriva", "Ingenuo estacional", "SES", "Holt", "HW aditivo", SARIMA)


class Pronosticador:
    """Ajusta modelos y recuerda los ya ajustados: la misma serie no se calcula dos veces."""

    def __init__(self, horizonte: int, periodo: int):
        self.h, self.m = horizonte, periodo
        self._memoria: dict = {}
        self.ajustes = 0
        self.sin_convergencia: list[str] = []

    def pronosticar(self, y: np.ndarray, modelo: str) -> np.ndarray:
        """Pronóstico de las próximas h semanas. La demanda no puede ser negativa."""
        y = np.asarray(y, dtype=float)
        if not np.isfinite(y).all():
            raise ValueError("La serie de entrenamiento tiene faltantes o infinitos.")
        clave = (modelo, y.tobytes())
        if clave not in self._memoria:
            pred = np.maximum(0.0, np.asarray(self._ajustar(y, modelo), dtype=float))
            if len(pred) != self.h or not np.isfinite(pred).all():
                raise RuntimeError(f"{modelo} entregó un pronóstico inválido.")
            self._memoria[clave] = pred
        return self._memoria[clave]

    def _ajustar(self, y: np.ndarray, modelo: str) -> np.ndarray:
        h, m = self.h, self.m
        if modelo == "Ingenuo simple":
            return np.repeat(y[-1], h)
        if modelo == "Deriva":
            return y[-1] + np.arange(1, h + 1) * (y[-1] - y[0]) / (len(y) - 1)
        if modelo == "Ingenuo estacional":
            return np.resize(y[-m:], h)
        with warnings.catch_warnings():
            # La convergencia se revisa abajo y queda registrada; los avisos repetidos no aportan.
            warnings.simplefilter("ignore", ConvergenceWarning)
            if modelo == "SES":
                ajuste = SimpleExpSmoothing(y, initialization_method="estimated").fit(optimized=True)
            elif modelo == "Holt":
                ajuste = Holt(y, initialization_method="estimated").fit(optimized=True)
            elif modelo == "HW aditivo":  # estacionalidad aditiva de 52 semanas, sin tendencia
                ajuste = ExponentialSmoothing(
                    y, trend=None, seasonal="add", seasonal_periods=m, initialization_method="estimated"
                ).fit(optimized=True)
            elif modelo == SARIMA:
                ajuste = SARIMAX(
                    y,
                    order=(1, 0, 0),
                    seasonal_order=(0, 1, 0, m),
                    trend="c",
                    enforce_stationarity=False,
                    enforce_invertibility=False,
                ).fit(disp=False, maxiter=200)
            else:
                raise ValueError(f"Modelo desconocido: {modelo}")
        self.ajustes += 1
        detalle = getattr(ajuste, "mle_retvals", None)
        convergio = detalle is None or detalle.get("converged", detalle.get("success", True))
        if not convergio:
            self.sin_convergencia.append(modelo)
        return ajuste.forecast(h)
