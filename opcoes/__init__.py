"""Ferramentas para analisar opções e acompanhar ações da B3.

Módulos:
  bs       Black-Scholes europeu: preço, gregas, volatilidade implícita e do evento
  payoff   estratégias com várias pernas: resultado no vencimento e antes dele
  dados    cotações (yfinance), cadeia de opções da B3 (opcoes.net.br) e Selic (BCB)
  alertas  regras de preço, estado diário e envio pelo Telegram

Nada aqui envia ordens a corretoras. Não é recomendação de investimento.
"""
