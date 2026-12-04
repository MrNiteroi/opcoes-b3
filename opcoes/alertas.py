"""Regras de alerta de preço, estado diário (cada aviso dispara uma vez por dia) e envio
pelo Telegram. As credenciais ficam fora do projeto, numa pasta do usuário."""

from __future__ import annotations

import json
import os
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path


def pasta_config() -> Path:
    """%APPDATA%\\AlertaPrecos no Windows; ~/.config/alerta-precos nos demais."""
    base = os.environ.get("APPDATA")
    return Path(base) / "AlertaPrecos" if base else Path.home() / ".config" / "alerta-precos"


ARQ_NOTIFICACAO = pasta_config() / "notificacao.json"
ARQ_ESTADO = pasta_config() / "estado_alertas.json"


@dataclass
class Regra:
    ativo: str
    abaixo: list[float] = field(default_factory=list)   # avisa quando o preço fica abaixo
    acima: list[float] = field(default_factory=list)    # avisa quando o preço chega ou passa
    queda_1h_pct: float = 0.0                           # avisa queda maior que X% na última hora

    @classmethod
    def de_dict(cls, d: dict) -> "Regra":
        return cls(d["ativo"].upper(), [float(x) for x in d.get("abaixo", [])],
                   [float(x) for x in d.get("acima", [])], float(d.get("queda_1h_pct", 0) or 0))


def carregar_regras(caminho: str | Path) -> list[Regra]:
    with open(caminho, encoding="utf-8") as fh:
        return [Regra.de_dict(d) for d in json.load(fh)["alertas"]]


def salvar_regras(regras: list[Regra], caminho: str | Path) -> None:
    dados = {"alertas": [{"ativo": r.ativo, "abaixo": r.abaixo, "acima": r.acima,
                          "queda_1h_pct": r.queda_1h_pct} for r in regras]}
    Path(caminho).write_text(json.dumps(dados, indent=2, ensure_ascii=False), encoding="utf-8")


def disparos(regra: Regra, preco: float, var_1h: float | None = None) -> list[tuple[str, str]]:
    """Lista (chave, mensagem) dos níveis atingidos pelo preço atual."""
    out = []
    for n in sorted(regra.abaixo, reverse=True):
        if preco < n:
            out.append((f"abaixo:{n:.2f}", f"{regra.ativo} caiu abaixo de R$ {n:.2f}: agora R$ {preco:.2f}"))
    for n in sorted(regra.acima):
        if preco >= n:
            out.append((f"acima:{n:.2f}", f"{regra.ativo} chegou a R$ {n:.2f}: agora R$ {preco:.2f}"))
    if regra.queda_1h_pct and var_1h is not None and var_1h <= -regra.queda_1h_pct / 100:
        out.append(("queda_1h", f"{regra.ativo} caiu {var_1h * 100:.1f}% na última hora: R$ {preco:.2f}"))
    return out


# ---------------------------------------------------------------- estado do dia
def _ler_estado(caminho: Path) -> dict:
    try:
        return json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def ja_avisados(ativo: str, hoje: date | None = None, caminho: Path = ARQ_ESTADO) -> set[str]:
    hoje = (hoje or date.today()).isoformat()
    return set(_ler_estado(caminho).get(ativo, {}).get(hoje, []))


def marcar_avisados(ativo: str, chaves: list[str], hoje: date | None = None, caminho: Path = ARQ_ESTADO) -> None:
    hoje = (hoje or date.today()).isoformat()
    est = _ler_estado(caminho)
    est[ativo] = {hoje: sorted(set(est.get(ativo, {}).get(hoje, [])) | set(chaves))}  # guarda só o dia
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text(json.dumps(est), encoding="utf-8")


# ---------------------------------------------------------------- notificação
def enviar_telegram(texto: str, caminho: Path = ARQ_NOTIFICACAO) -> bool:
    """Envia pelo bot configurado em notificacao.json. Devolve False se não houver config."""
    try:
        cfg = json.loads(caminho.read_text(encoding="utf-8")).get("telegram") or {}
    except (OSError, ValueError):
        return False
    if not (cfg.get("bot_token") and cfg.get("chat_id")):
        return False
    url = (f"https://api.telegram.org/bot{cfg['bot_token']}/sendMessage?"
           + urllib.parse.urlencode({"chat_id": cfg["chat_id"], "text": texto}))
    with urllib.request.urlopen(url, timeout=20):
        return True
