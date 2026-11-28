#!/usr/bin/env python3
"""Corre o site (index.html) com cada ficheiro de bt/, deixa o auto-builder montar 4 equipas
para 440 e 480 e compara com os scores reais. Precisa de: pip install playwright && playwright install chromium

Uso: python -m http.server 8765 (na pasta do repositório) e depois python scripts/backtest_run.py   (escreve bt/resultados.json e imprime um resumo)
"""
import asyncio
import json
import os
import sys

from playwright.async_api import async_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BT = os.path.join(ROOT, "bt")
KEY = "sorare-set-builder-v6"
SLOTS = ["GK", "DF", "MD", "FW", "EX"]
TARGETS = {4: 440, 5: 480}


async def run_one(browser, entry, level):
    data = json.load(open(os.path.join(BT, entry["file"]), encoding="utf-8"))
    body = json.dumps(data)
    page = await browser.new_page(viewport={"width": 1500, "height": 900})
    errs = []
    page.on("pageerror", lambda e: errs.append(str(e)))
    await page.route("**/data/data.json", lambda r: r.fulfill(status=200, content_type="application/json", body=body))
    await page.goto(os.environ.get("SITE", "http://localhost:8765") + "/index.html")
    await page.wait_for_function("!document.querySelector('#loadmsg').textContent.startsWith('A carregar')", timeout=120000)
    # período: todas as datas (a janela já só tem os jogos dessas 48 h)
    for w in ("dFrom", "dTo"):
        await page.click(f"#{w}")
        await page.click("[data-dpq=all]")
    await page.select_option("#lvl", str(level))
    await page.click("[data-act=clearall]")
    await page.click("[data-act=auto]")
    await page.wait_for_timeout(500)
    state = json.loads(await page.evaluate(f"localStorage.getItem('{KEY}')"))
    pmeta = await page.eval_on_selector_all(".team .tst", "els=>els.map(e=>e.innerText.replace(/\\s+/g,' '))")
    await page.close()
    if errs:
        raise RuntimeError(errs)
    cards = {c[0]: c for c in data["galleries"][next(iter(data["galleries"]))]}
    eds = data["editions"]
    teams = []
    for t, pm in zip(state["teams"], pmeta):
        total, rows = 0.0, []
        for s in SLOTS:
            cid = t["slots"].get(s)
            if not cid:
                continue
            slug, gid = cid[2:].split("@", 1)
            card = cards[slug]
            bonus = eds.get(card[2], {}).get("bonus", 0) / 100
            mult = 1 + bonus + (0.5 if t.get("cap") == s else 0)
            sc = data["actual"].get(f"{card[1]}@{gid}", 0)
            total += sc * mult
            rows.append({"slot": s, "player": card[1], "edition": card[2], "cap": t.get("cap") == s, "score": sc, "pts": round(sc * mult, 1)})
        teams.append({"total": round(total, 1), "pred": pm, "cards": rows})
    return teams


async def main():
    index = json.load(open(os.path.join(BT, "index.json")))
    results = []
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        for e in index:
            for level, target in TARGETS.items():
                teams = await run_one(browser, e, level)
                hit = [t for t in teams if t["total"] >= target]
                results.append({**e, "target": target, "teams": teams, "hits": len(hit)})
                print(f'{e["name"]:<32} {e["variant"]:<6} meta {target}: '
                      + " | ".join(f'{t["total"]:>5.0f}' for t in teams)
                      + f'  -> {len(hit)} equipa(s) passam', flush=True)
        await browser.close()
    json.dump(results, open(os.path.join(BT, "resultados.json"), "w"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
