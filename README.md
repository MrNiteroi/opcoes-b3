# Painel de opções e ações da B3

Ferramenta em Python para **calcular o payoff de estratégias com opções**, precificar
opções por **Black-Scholes**, consultar a **cadeia de opções da B3** e **monitorar
ações com alertas de preço** — numa interface web (Streamlit) e num monitor de terminal.

Tudo é **somente leitura**: nada aqui envia ordens a corretoras.

> Não é recomendação de investimento. Os cálculos são teóricos (modelo europeu, sem
> dividendos) e as cotações chegam com atraso. Confira preços e custos na sua corretora.

![Payoff de uma trava de alta com calls](docs/payoff.png)

## O que tem no painel

| Aba | O que faz |
|---|---|
| **Payoff de estratégias** | Monte qualquer combinação de calls, puts e ações (comprado ou vendido) ou parta de uma estratégia pronta: compra de call/put, venda coberta, put protetora, travas de alta e de baixa, straddle e strangle. Mostra o resultado **no vencimento** e **hoje** (Black-Scholes), o custo de montagem, o ganho e a perda máximos e os pontos de equilíbrio. Os prêmios iniciais vêm do preço teórico e podem ser trocados pelos do mercado. |
| **Calculadora Black-Scholes** | Preço teórico e gregas (delta, gamma, vega, theta por dia útil, rho), volatilidade implícita a partir do prêmio e a **volatilidade de um evento**: com dois vencimentos, separa a volatilidade "normal" do movimento que o mercado embute para um balanço ou decisão de juros (e a queda da volatilidade depois dele, o *IV crush*). |
| **Cadeia de opções** | Opções de qualquer ação da B3 por vencimento, com strike, distância do preço, último negócio, volume e volatilidade implícita; e o movimento que o mercado embute até o vencimento (straddle no strike mais próximo). |
| **Monitor e alertas** | Cotações de uma lista de ativos, gráfico de candles e um editor de alertas de preço que gera o arquivo do monitor. |

![Cadeia de opções](docs/cadeia.png)

## Monitor de alertas (terminal)

`monitor_alertas.py` roda durante o pregão (10h às 17h55, horário de Brasília) e avisa
quando um ativo cruza um nível ou cai mais que X% em uma hora — no terminal, num popup do
Windows e, se configurado, no **Telegram**. Cada aviso dispara uma vez por dia.

```bash
cp alertas.exemplo.json alertas.json      # ou baixe o arquivo pela aba "Monitor e alertas"
python monitor_alertas.py --teste         # testa os avisos
python monitor_alertas.py                 # acompanha a cada 5 minutos
python monitor_alertas.py --uma-vez       # confere uma vez (bom para o Agendador de Tarefas)
```

Para receber no Telegram, crie um bot no @BotFather e rode `python configurar_telegram.py`.
O token fica **fora do projeto** (`%APPDATA%\AlertaPrecos` no Windows, `~/.config/alerta-precos`
nos demais) e nunca é impresso.

## Como rodar

```bash
python -m venv .venv
.\.venv\Scripts\Activate.ps1          # Windows (PowerShell)
# source .venv/bin/activate           # Linux/macOS
python -m pip install -r requirements.txt

streamlit run app.py                  # abre o painel no navegador
pytest                                # testes da biblioteca
```

## Estrutura

```
opcoes/
  bs.py         Black-Scholes: preço, gregas, volatilidade implícita e do evento, dias úteis
  payoff.py     pernas, resultado no vencimento e antes dele, extremos e pontos de equilíbrio
  dados.py      cotações (yfinance), cadeia da B3 (opcoes.net.br) e Selic (BCB, SGS 432)
  alertas.py    regras de preço, estado diário e envio pelo Telegram
app.py                 painel Streamlit
monitor_alertas.py     monitor de alertas no terminal
configurar_telegram.py liga os alertas ao seu bot
tests/                 testes (paridade put-call, volatilidade implícita, payoffs, alertas)
```

## Fontes de dados

- **Yahoo Finance** (`yfinance`): cotações e histórico; ações da B3 com cerca de 15 minutos
  de atraso. Códigos da B3 como `PETR4` viram `PETR4.SA` automaticamente.
- **opcoes.net.br**: cadeia de opções da B3 por um endpoint público e **não oficial**. O
  preço é o do **último negócio**, que pode ser antigo; o site limita a frequência de consultas.
- **Banco Central do Brasil** (SGS 432): Selic meta, usada como taxa de juros padrão.
