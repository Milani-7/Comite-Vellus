"""
SAÚDE DO ROBÔ — registra o que funcionou e o que falhou em cada execução.

Toda fonte de dados e todo indicador passam por aqui. No fim, o resumo vai para o
Telegram: se algo quebrou, você fica sabendo no mesmo dia.
"""

import traceback


def resumir_erro(erro):
    """Traduz erros técnicos para uma frase curta."""
    nome = erro.__class__.__name__
    resp = getattr(erro, "response", None)
    if resp is not None and getattr(resp, "status_code", None):
        return f"o site respondeu com erro {resp.status_code}"
    if nome in ("ProxyError", "ConnectionError", "ConnectTimeout", "ReadTimeout", "Timeout", "SSLError"):
        return "não foi possível conectar ao site (fora do ar ou lento)"
    if nome == "KeyError":
        return f"o formato do arquivo mudou (campo {erro} não encontrado)"
    return f"{nome}: {str(erro)[:120]}"


class Saude:
    def __init__(self):
        self.fontes = {}       # nome -> (ok, detalhe)
        self.cobertura = {}    # (setor, indicador) -> [com dado, total]
        self.avisos = []       # vão para o Telegram
        self.detalhes = []     # só para a aba Saúde do Excel

    def fonte(self, nome, ok, detalhe=""):
        self.fontes[nome] = (bool(ok), detalhe)
        print(f"  [{'OK' if ok else 'FALHA'}] {nome}: {detalhe}")

    def falha(self, nome, erro):
        """Registra uma exceção de forma curta (o detalhe completo vai para o log do GitHub)."""
        traceback.print_exc()
        self.fonte(nome, False, resumir_erro(erro))

    def contar(self, setor, indicador, tem_dado):
        c = self.cobertura.setdefault((setor, indicador), [0, 0])
        c[0] += int(bool(tem_dado))
        c[1] += 1

    def aviso(self, texto):
        if texto not in self.avisos:
            self.avisos.append(texto)

    def detalhe(self, texto):
        if texto not in self.detalhes:
            self.detalhes.append(texto)

    def problemas(self, cobertura_minima=0.6):
        """Lista o que merece atenção: fontes com falha e indicadores com pouca cobertura."""
        lista = [f"Fonte com falha: {n} ({d})" for n, (ok, d) in self.fontes.items() if not ok]
        for (setor, ind), (com, tot) in self.cobertura.items():
            if tot and com / tot < cobertura_minima:
                lista.append(f"{setor.capitalize()} · {ind}: dado em só {com}/{tot} empresas")
        return lista + self.avisos

    def tabela(self):
        linhas = [{"Tipo": "Fonte", "Item": n, "Status": "OK" if ok else "FALHA", "Detalhe": d}
                  for n, (ok, d) in self.fontes.items()]
        linhas += [{"Tipo": "Cobertura", "Item": f"{s.capitalize()} · {i}", "Status": f"{c}/{t}",
                    "Detalhe": f"{c / t:.0%}" if t else "-"} for (s, i), (c, t) in self.cobertura.items()]
        linhas += [{"Tipo": "Aviso", "Item": a, "Status": "", "Detalhe": ""} for a in self.avisos]
        linhas += [{"Tipo": "Detalhe", "Item": a, "Status": "", "Detalhe": ""} for a in self.detalhes]
        return linhas
