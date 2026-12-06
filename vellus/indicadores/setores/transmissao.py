"""Indicadores de transmissão (CVM ITR/DFP, point-in-time) e valuation com preço de mercado.

Contabilidade IFRS das transmissoras: a receita e o lucro seguem o ativo de contrato (IFRS 15), não o caixa
regulatório (RAP). Por isso o EBITDA aqui é "EBITDA IFRS" (marcado), e o fluxo de caixa operacional também traz
o investimento em obras (pode ficar negativo em fase de construção → dívida/FCO deixa de fazer sentido e some).
RAP, reajustes e revisões tarifárias: ANEEL inacessível → marcados como indisponíveis (ver ARQUITETURA.md).
"""

from __future__ import annotations

import math

import numpy as np

INDISPONIVEIS = {
    "rap_ciclo": "ANEEL inacessível (bloqueio de rede): RAP do ciclo não disponível",
    "revisao_tarifaria": "ANEEL inacessível: calendário de revisões não disponível",
}


def valuation(mcap: float, lucro_12m: float, pl: float, divida_liquida: float, pl_nao_controladores: float,
              ebitda_12m: float, fco_12m: float, dy_12m: float, ntnb_10a: float) -> dict[str, float]:
    """Múltiplos com o valor de mercado do dia. EV = valor de mercado + dívida líquida + não controladores."""
    nan = float("nan")

    def div(a: float, b: float) -> float:
        return a / b if b and not math.isnan(b) and b > 0 and not math.isnan(a) else nan

    ev = mcap + np.nan_to_num(divida_liquida) + np.nan_to_num(pl_nao_controladores)
    return {
        "valor_mercado": mcap,
        "ev": ev,
        "pl_preco_lucro": div(mcap, lucro_12m),
        "pvp": div(mcap, pl),
        "ev_ebitda": div(ev, ebitda_12m),
        "ev_fco": div(ev, fco_12m),
        "spread_dy_ntnb": dy_12m - ntnb_10a if not (math.isnan(dy_12m) or math.isnan(ntnb_10a)) else nan,
    }
