# Sorare Set Builder (futebol)

Site para escolher equipas do modo **Sorare Set** (Hot Streaks): projeção de cada jogador com o modelo da escada decisiva + All-Around (ação a ação, ajustado ao que o adversário permite: passes, último terço, remates, volume de jogo), odds dos jogos, % de titular, e um auto-builder que maximiza a probabilidade de cada equipa bater a meta do seu nível.

## Como funciona

- `scripts/fetch_data.py` vai buscar os jogos do Set atual, os jogadores, as galerias e as odds, e escreve `data/data.json`.
- O GitHub Actions (`.github/workflows/update.yml`) corre o script de hora em hora (odds só quando têm mais de 20 h, para caber nos 500 créditos/mês do plano grátis) e publica o site no GitHub Pages. Os dados não ficam no repositório: cada execução vai buscar os dados publicados antes (para reaproveitar as odds) e publica os novos.
- `index.html` é o site: carrega o `data/data.json` e faz toda a simulação no browser.

## Configuração

- **Segredos** (Settings → Secrets and variables → Actions): `SORARE_API_KEY` e `ODDS_API_KEY`.
- **Pages** (Settings → Pages): Source = **GitHub Actions**.
- **Galerias e bónus**: `config.json` — junta os slugs do Sorare dos teus amigos em `users` e ajusta os bónus de cada versão de carta em `editions`.

Para atualizar à mão: Actions → *Atualizar dados e publicar* → *Run workflow*.

## Teste com jornadas passadas (backtest)

```
SORARE_API_KEY=... python scripts/backtest.py          # constrói bt/*.json (dados "como antes" de cada janela de 48 h)
python -m http.server 8765 &                            # serve o site localmente
python scripts/backtest_run.py                          # auto-builder para 440 e 480 e comparação com os scores reais
```
Precisa de `pip install playwright && playwright install chromium`. As janelas estão no topo de `scripts/backtest.py`.
