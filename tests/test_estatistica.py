import numpy as np
import pytest

from vellus.modelagem.estatistica import ols, p_valor_t, robustez, t_critico


@pytest.mark.parametrize("t,gl,esperado", [(2.0, 10, 0.0733880), (1.96, 1000, 0.0502732), (3.2, 40, 0.0026907),
                                           (-2.5, 16, 0.0236742)])
def test_p_valor_bate_com_tabela(t, gl, esperado):
    assert p_valor_t(t, gl) == pytest.approx(esperado, abs=1e-6)


def test_t_critico():
    assert t_critico(16) == pytest.approx(2.1199053, abs=1e-6)


def test_ols_recupera_inclinacao():
    rng = np.random.default_rng(1)
    x = rng.normal(size=200)
    r = ols(1.0 + 0.5 * x + rng.normal(scale=0.3, size=200), x)
    assert r.b == pytest.approx(0.5, abs=0.06)
    lo, hi = r.ic()
    assert lo < 0.5 < hi
    assert r.p_hac < 1e-6


def test_passeios_aleatorios_independentes_enganam_em_nivel():
    """Duas séries independentes com tendência parecem relacionadas em nível; em variações, não."""
    rng = np.random.default_rng(7)
    falsos_nivel = falsos_dif = 0
    for _ in range(200):
        y, x = np.cumsum(rng.normal(size=60)), np.cumsum(rng.normal(size=60))
        rb = robustez(y, x, [str(i) for i in range(60)])
        falsos_nivel += abs(rb.base.b / rb.base.se) > 2
        falsos_dif += rb.dif.p_hac < 0.05
    assert falsos_nivel > 100        # a maioria "significante" com o erro-padrão comum
    assert falsos_dif < 25           # em variações volta para ~5%


def test_veredito():
    rng = np.random.default_rng(3)
    x = np.cumsum(rng.normal(size=40))
    assert robustez(2 * x + rng.normal(size=40), x, [str(i) for i in range(40)]).veredito == "Robusta"
    ruido = robustez(rng.normal(size=40), rng.normal(size=40), [str(i) for i in range(40)])
    assert ruido.veredito == "Sem relação confiável"
