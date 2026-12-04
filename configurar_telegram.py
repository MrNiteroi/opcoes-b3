"""Liga os alertas ao seu bot do Telegram: descobre o chat_id e manda uma mensagem de teste.

Antes de rodar:
  1. Crie um bot no @BotFather e copie o token.
  2. Rode este script uma vez: ele cria o arquivo de configuração fora do projeto
     (%APPDATA%\\AlertaPrecos\\notificacao.json no Windows, ~/.config/alerta-precos nos demais).
  3. Cole o token em "telegram" -> "bot_token", abra o seu bot no Telegram, mande /start
     e rode o script de novo.
O token nunca é impresso nem salvo dentro do projeto.
"""

import json
import shutil
import urllib.parse
import urllib.request
from pathlib import Path

from opcoes.alertas import ARQ_NOTIFICACAO

EXEMPLO = Path(__file__).with_name("notificacao.exemplo.json")


def api(token: str, metodo: str, **params) -> dict:
    url = f"https://api.telegram.org/bot{token}/{metodo}"
    if params:
        url += "?" + urllib.parse.urlencode(params)
    with urllib.request.urlopen(url, timeout=20) as r:
        return json.load(r)


def main() -> None:
    if not ARQ_NOTIFICACAO.exists():
        ARQ_NOTIFICACAO.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(EXEMPLO, ARQ_NOTIFICACAO)
        raise SystemExit(f"Criei {ARQ_NOTIFICACAO}. Cole o token do bot em telegram.bot_token e rode de novo.")
    cfg = json.loads(ARQ_NOTIFICACAO.read_text(encoding="utf-8"))
    tg = cfg.setdefault("telegram", {})
    token = (tg.get("bot_token") or "").strip()
    if not token or ":" not in token:
        raise SystemExit(f"telegram.bot_token vazio ou inválido em {ARQ_NOTIFICACAO}.")

    try:
        me = api(token, "getMe")["result"]
    except Exception as e:  # noqa: BLE001
        raise SystemExit(f"Token recusado pelo Telegram ({e.__class__.__name__}). Confira no @BotFather.")
    print(f"Bot encontrado: @{me['username']}")

    msgs = api(token, "getUpdates").get("result", [])
    chats = [u["message"]["chat"] for u in msgs if "message" in u and u["message"]["chat"]["type"] == "private"]
    if not chats:
        raise SystemExit(f"Nenhuma mensagem recebida. Abra t.me/{me['username']}, mande /start e rode de novo.")
    tg["chat_id"] = str(chats[-1]["id"])
    ARQ_NOTIFICACAO.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
    print("chat_id salvo.")

    api(token, "sendMessage", chat_id=tg["chat_id"],
        text="Alertas de preço conectados. Você vai receber os avisos aqui.")
    print("Mensagem de teste enviada. Confira o Telegram.")


if __name__ == "__main__":
    main()
