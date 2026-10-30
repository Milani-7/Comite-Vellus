"""
Processa os comandos que você manda ao robô no Telegram (/compra, /venda, /carteira...).
Roda sozinho de hora em hora no GitHub (workflow "Comandos Vellus").
"""

from pathlib import Path

import carteira
import mensageria

OFFSET = Path(__file__).resolve().parent / "dados" / "telegram_offset.txt"


def main():
    if not mensageria.configurado():
        print("Telegram não configurado.")
        return
    offset = int(OFFSET.read_text().strip()) if OFFSET.exists() else 0
    msgs, novo = mensageria.ler_comandos(offset)
    trans = carteira.ler_transacoes()
    mudou = False
    for texto in msgs:
        antes = len(trans)
        trans, resposta = carteira.aplicar_comando(texto, trans)
        mudou |= len(trans) != antes
        if resposta:
            mensageria.enviar(resposta, html=False)
    if mudou:
        carteira.salvar_transacoes(trans)
    OFFSET.parent.mkdir(exist_ok=True)
    OFFSET.write_text(str(novo))
    print(f"{len(msgs)} comando(s) processado(s).")


if __name__ == "__main__":
    main()
