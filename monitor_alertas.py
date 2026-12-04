"""Monitor de alertas de preço para qualquer ativo (SOMENTE LEITURA: nunca envia ordens).

Lê as regras de um JSON (veja alertas.exemplo.json), consulta os preços a cada N minutos
durante o pregão da B3 e avisa quando um nível é atingido: no terminal, num popup do
Windows e, se configurado, no Telegram. Cada aviso dispara uma vez por dia.

Uso:
  python monitor_alertas.py                       # usa alertas.json, a cada 5 minutos
  python monitor_alertas.py --regras minhas.json --intervalo 3
  python monitor_alertas.py --uma-vez             # confere uma vez e sai (bom para agendador)
  python monitor_alertas.py --teste               # só testa os avisos

Os preços vêm do Yahoo Finance, com cerca de 15 minutos de atraso para a B3.
Não é recomendação de investimento.
"""

from __future__ import annotations

import argparse
import sys
import threading
import time
from datetime import datetime, timedelta, timezone

from opcoes import alertas, dados

ABRE, FECHA = 10 * 60, 17 * 60 + 55  # pregão em minutos, horário de Brasília


def agora_brasilia() -> datetime:
    try:
        from zoneinfo import ZoneInfo
        return datetime.now(ZoneInfo("America/Sao_Paulo"))
    except Exception:  # noqa: BLE001 - Windows sem tzdata: Brasília não tem horário de verão
        return datetime.now(timezone(timedelta(hours=-3)))


def em_pregao(t: datetime) -> bool:
    minutos = t.hour * 60 + t.minute
    return t.weekday() < 5 and ABRE <= minutos <= FECHA


def popup(titulo: str, texto: str) -> None:
    """Popup no Windows, sem travar o loop. Em outros sistemas, não faz nada."""
    if sys.platform != "win32":
        return
    import ctypes

    flags = 0x30 | 0x1000 | 0x40000  # ícone de aviso | modal do sistema | sempre por cima
    threading.Thread(target=ctypes.windll.user32.MessageBoxW,
                     args=(None, texto, titulo, flags), daemon=True).start()


def avisar(titulo: str, texto: str) -> None:
    print(f"[{agora_brasilia():%H:%M}] {titulo}: {texto}")
    popup(titulo, texto)
    try:
        if alertas.enviar_telegram(f"{titulo}\n{texto}"):
            print("          Telegram enviado")
    except Exception as e:  # noqa: BLE001 - falha de envio não derruba o monitor
        print(f"          Telegram falhou: {e}")


def conferir(regras: list[alertas.Regra]) -> None:
    for r in regras:
        try:
            p = dados.cotacao(r.ativo)["preco"]
            tend = dados.tendencia_do_dia(r.ativo) if r.queda_1h_pct else None
        except Exception as e:  # noqa: BLE001
            print(f"[{agora_brasilia():%H:%M}] {r.ativo}: sem cotação ({e.__class__.__name__})")
            continue
        ja = alertas.ja_avisados(r.ativo)
        novos = [(k, m) for k, m in alertas.disparos(r, p, tend and tend["var_1h"]) if k not in ja]
        for _, msg in novos:
            avisar(f"Alerta {r.ativo}", msg)
        if novos:
            alertas.marcar_avisados(r.ativo, [k for k, _ in novos])
        else:
            print(f"[{agora_brasilia():%H:%M}] {r.ativo}: R$ {p:.2f}, nenhum nível novo")


def main() -> None:
    ap = argparse.ArgumentParser(description="Alertas de preço (somente leitura)")
    ap.add_argument("--regras", default="alertas.json", help="JSON com as regras (veja alertas.exemplo.json)")
    ap.add_argument("--intervalo", type=float, default=5, help="minutos entre consultas")
    ap.add_argument("--uma-vez", action="store_true", help="confere uma vez e sai")
    ap.add_argument("--teste", action="store_true", help="mostra um aviso de teste e sai")
    a = ap.parse_args()

    if a.teste:
        avisar("Teste de alerta", "Se você está vendo isto, os avisos estão funcionando.")
        time.sleep(2)
        return

    regras = alertas.carregar_regras(a.regras)
    print(f"{len(regras)} regra(s): {', '.join(r.ativo for r in regras)}")
    if a.uma_vez:
        conferir(regras)
        return

    while True:
        t = agora_brasilia()
        if t.weekday() >= 5 or t.hour * 60 + t.minute > FECHA:
            print("Pregão encerrado. Até a próxima.")
            return
        if em_pregao(t):
            conferir(regras)
        else:
            print(f"[{t:%H:%M}] Aguardando a abertura (10:00)...")
        time.sleep(a.intervalo * 60)


if __name__ == "__main__":
    main()
