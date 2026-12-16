"""Estatística mínima para testar as regressões que viram premissas dos modelos (só numpy).

A pergunta é sempre a mesma: dá para confiar nesta regressão? Os testes pegam as armadilhas mais comuns:
- erro-padrão subestimado por autocorrelação → erro-padrão robusto de Newey-West (HAC) e intervalo de 95%;
- correlação espúria entre séries em nível → refaz a regressão em variações (Δy contra Δx);
- resultado carregado por uma observação (ex.: 2020) → tira a observação mais influente;
- relação que muda com o tempo → compara a 1ª e a 2ª metade da amostra.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np


def _betacf(a: float, b: float, x: float) -> float:
    """Fração contínua da beta incompleta (Numerical Recipes, 6.4)."""
    tiny = 1e-300
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c, d = 1.0, 1.0 - qab * x / qap
    d = 1.0 / (d if abs(d) > tiny else tiny)
    h = d
    for m in range(1, 300):
        m2 = 2 * m
        for aa in (m * (b - m) * x / ((qam + m2) * (a + m2)), -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))):
            d = 1.0 + aa * d
            d = 1.0 / (d if abs(d) > tiny else tiny)
            c = 1.0 + aa / c
            c = c if abs(c) > tiny else tiny
            h *= d * c
        if abs(d * c - 1.0) < 1e-12:
            break
    return h


def _betainc(a: float, b: float, x: float) -> float:
    """Beta incompleta regularizada I_x(a, b)."""
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    ln = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log(1 - x)
    if x < (a + 1) / (a + b + 2):
        return math.exp(ln) * _betacf(a, b, x) / a
    return 1.0 - math.exp(ln) * _betacf(b, a, 1 - x) / b


def p_valor_t(t: float, gl: int) -> float:
    """p-valor bicaudal da distribuição t de Student."""
    if gl <= 0 or not math.isfinite(t):
        return float("nan")
    return _betainc(gl / 2.0, 0.5, gl / (gl + t * t))


def t_critico(gl: int, alfa: float = 0.05) -> float:
    """t tal que p-valor bicaudal = alfa (bisseção)."""
    lo, hi = 0.0, 100.0
    for _ in range(100):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if p_valor_t(mid, gl) > alfa else (lo, mid)
    return (lo + hi) / 2


@dataclass
class Reg:
    a: float
    b: float
    se: float          # erro-padrão comum da inclinação
    se_hac: float      # erro-padrão de Newey-West
    r2: float
    n: int
    dw: float          # Durbin-Watson: ≈ 2 ok; perto de 0 = resíduos autocorrelacionados
    resid: np.ndarray = field(repr=False)
    cov_hac: np.ndarray = field(repr=False, default_factory=lambda: np.zeros((2, 2)))  # covariância (a, b)

    @property
    def t_hac(self) -> float:
        return self.b / self.se_hac if self.se_hac > 0 else float("nan")

    @property
    def p_hac(self) -> float:
        return p_valor_t(self.t_hac, self.n - 2)

    def ic(self, alfa: float = 0.05) -> tuple[float, float]:
        m = t_critico(self.n - 2, alfa) * self.se_hac
        return self.b - m, self.b + m

    def meia_ic_previsao(self, x0: float, alfa: float = 0.05) -> float:
        """Meia-largura do IC da reta no ponto x0 (incerteza da previsão média, não de um ponto isolado)."""
        v = np.array([1.0, x0])
        return t_critico(self.n - 2, alfa) * math.sqrt(max(float(v @ self.cov_hac @ v), 0.0))


def ols(y: np.ndarray, x: np.ndarray, lags: int | None = None) -> Reg:
    """y = a + b·x por mínimos quadrados, com erro-padrão comum e de Newey-West."""
    y, x = np.asarray(y, float), np.asarray(x, float)
    n = len(y)
    X = np.column_stack([np.ones(n), x])
    XtX_inv = np.linalg.inv(X.T @ X)
    coef = XtX_inv @ X.T @ y
    e = y - X @ coef
    s2 = e @ e / (n - 2)
    se = math.sqrt(s2 * XtX_inv[1, 1])
    L = int(math.floor(4 * (n / 100) ** (2 / 9))) if lags is None else lags
    Xe = X * e[:, None]
    S = Xe.T @ Xe
    for k in range(1, L + 1):
        w = 1 - k / (L + 1)
        G = Xe[k:].T @ Xe[:-k]
        S += w * (G + G.T)
    V = XtX_inv @ S @ XtX_inv * n / (n - 2)
    r2 = 1 - (e @ e) / ((y - y.mean()) @ (y - y.mean()))
    dw = float(np.sum(np.diff(e) ** 2) / (e @ e))
    return Reg(float(coef[0]), float(coef[1]), se, math.sqrt(max(V[1, 1], 0.0)), float(r2), n, dw, e, V)


@dataclass
class Robustez:
    base: Reg
    dif: Reg                 # em variações
    sem: Reg                 # sem a observação mais influente
    sem_rotulo: str
    loo_min: float           # menor e maior inclinação tirando uma observação por vez
    loo_max: float
    metade1: Reg
    metade2: Reg
    rotulos: tuple[str, str]  # períodos das metades
    em_nivel: bool = True     # False = a regressão já é em taxas de crescimento (o teste em variações não se aplica)

    @property
    def z_metades(self) -> float:
        """Diferença entre as inclinações das metades em desvios-padrão (> 2 = mudou de tamanho)."""
        m1, m2 = self.metade1, self.metade2
        return abs(m1.b - m2.b) / math.sqrt(m1.se_hac ** 2 + m2.se_hac ** 2)

    @property
    def veredito(self) -> str:
        b, falhas = self.base, []
        if b.p_hac >= 0.10:
            return "Sem relação confiável"
        if self.em_nivel and (np.sign(self.dif.b) != np.sign(b.b) or self.dif.p_hac >= 0.10):
            falhas.append("some em variações (pode ser tendência em comum)")
        if np.sign(self.metade1.b) != np.sign(self.metade2.b):
            falhas.append("troca de sinal entre as metades")
        elif self.z_metades > 2:
            falhas.append("muda de tamanho entre as metades")
        if np.sign(self.sem.b) != np.sign(b.b) or self.sem.p_hac >= 0.10:
            falhas.append(f"depende de {self.sem_rotulo}")
        if b.p_hac >= 0.05:
            falhas.append("significância só a 10%")
        return "Robusta" if not falhas else "Frágil: " + "; ".join(falhas)


def robustez(y, x, rotulos: list[str], em_nivel: bool = True) -> Robustez:
    y, x = np.asarray(y, float), np.asarray(x, float)
    n = len(y)
    base = ols(y, x)
    dif = ols(np.diff(y), np.diff(x))
    # influência: distância de Cook
    X = np.column_stack([np.ones(n), x])
    h = np.einsum("ij,jk,ik->i", X, np.linalg.inv(X.T @ X), X)
    s2 = base.resid @ base.resid / (n - 2)
    cook = base.resid ** 2 / (2 * s2) * h / (1 - h) ** 2
    i = int(np.argmax(cook))
    m = np.ones(n, bool)
    m[i] = False
    sem = ols(y[m], x[m])
    loo = []
    for j in range(n):
        mm = np.ones(n, bool)
        mm[j] = False
        loo.append(ols(y[mm], x[mm]).b)
    k = n // 2
    return Robustez(base, dif, sem, str(rotulos[i]), float(min(loo)), float(max(loo)), ols(y[:k], x[:k]),
                    ols(y[k:], x[k:]), (f"{rotulos[0]}–{rotulos[k - 1]}", f"{rotulos[k]}–{rotulos[-1]}"), em_nivel)
