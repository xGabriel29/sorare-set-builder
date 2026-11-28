#!/usr/bin/env python3
"""Teste do modelo em jornadas passadas.

Para cada janela de até 48 h, constrói um data.json "como se fosse antes da janela"
(forma, minutos, perfis de equipa e odds do Sorare só com informação anterior),
com as cartas da galeria. Depois o scripts/backtest_run.py corre o site com esse ficheiro,
deixa o auto-builder montar 4 equipas para 440 e 480 e compara com os scores reais.

Uso: SORARE_API_KEY=... python scripts/backtest.py   (escreve bt/*.json)
"""
import json
import os
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fetch_data as F  # noqa: E402

USER = F.CFG["users"][0]
OUTDIR = os.path.join(F.ROOT, "bt")
WINDOWS = [  # (nome, início UTC) — cada janela dura 48 h
    ("Jornada 21–22 nov (sáb–dom)", "2026-11-21T00:00:00Z"),
    ("Jornada 7–8 nov (sáb–dom)", "2026-11-07T00:00:00Z"),
    ("Jornada 31 out–1 nov (sáb–dom)", "2026-10-31T00:00:00Z"),
    ("Europa 24–25 nov (ter–qua)", "2026-11-24T00:00:00Z"),
    ("Europa 25–26 nov (qua–qui)", "2026-11-25T00:00:00Z"),
    ("Europa 4–5 nov (qua–qui)", "2026-11-04T00:00:00Z"),
    ("Europa 5–6 nov (qui–sex)", "2026-11-05T00:00:00Z"),
]


def parse(t):
    return datetime.fromisoformat(t.replace("Z", "+00:00"))


def window_games(set_slug, start):
    a = parse(start)
    b = a + timedelta(days=2)
    team = "... on Club{ slug name shortName pictureUrl }"
    q = ('{ cardSet { cardSet(slug:"%s", sport:FOOTBALL) { w: competitionGames(fromDate:"%s", toDate:"%s") '
         '{ competition{ slug } games { ... on Game { id date statusTyped homeGoals awayGoals homeTeam{ %s } awayTeam{ %s } '
         'homeStats{ %s } awayStats{ %s } } } } } } }') % (set_slug, F.iso(a), F.iso(b), team, team, F.SO_ODDS, F.SO_ODDS)
    out = []
    for cg in F.gql(q)["cardSet"]["cardSet"]["w"]:
        lg = cg["competition"]["slug"]
        for g in cg["games"]:
            if not g or g.get("statusTyped") != "played":
                continue
            out.append({"id": g["id"], "t": g["date"], "lg": F.LEAGUE_NAME.get(lg, lg), "so": F.sorare_odds(g), "odds": None,
                        "home": {"s": g["homeTeam"]["slug"], "n": g["homeTeam"]["name"], "sn": g["homeTeam"].get("shortName"),
                                 "pic": F.short(g["homeTeam"].get("pictureUrl"))},
                        "away": {"s": g["awayTeam"]["slug"], "n": g["awayTeam"]["name"], "sn": g["awayTeam"].get("shortName"),
                                 "pic": F.short(g["awayTeam"].get("pictureUrl"))}})
    return out


def club_history(slugs):
    stats = "... on FootballTeamGameStats { " + " ".join(F.TEAM_STATS) + " }"
    res = {}
    for ch in F.chunks(slugs, 5):
        q = "{ football { " + " ".join(
            f'c{i}: club(slug:"{s}") {{ slug latestGames(first:25){{ nodes{{ id date statusTyped homeTeam{{ slug }} awayTeam{{ slug }} '
            f'homeStats{{ {stats} }} awayStats{{ {stats} }} }} }} }}' for i, s in enumerate(ch)) + " } }"
        for v in F.gql(q)["football"].values():
            res[v["slug"]] = [g for g in v["latestGames"]["nodes"]
                              if g and g.get("statusTyped") == "played" and g.get("homeStats") and g.get("awayStats")]
    return res


def main():
    os.makedirs(OUTDIR, exist_ok=True)
    live = json.load(open(F.OUT, encoding="utf-8"))
    st = F.fetch_set()
    F.log("Galeria…")
    cards = F.fetch_gallery(USER, st["customCardEditionNames"])
    slugs = sorted({c[1] for c in cards})
    F.log(f"{len(cards)} cartas, {len(slugs)} jogadores; histórico de scores…")
    raw = F.fetch_players(slugs, last=28, batch=8)

    wins = []
    for name, start in WINDOWS:
        gs = window_games(st["slug"], start)
        F.log(f"{name}: {len(gs)} jogos")
        wins.append((name, start, gs))
    clubs = sorted({g[k]["s"] for _, _, gs in wins for g in gs for k in ("home", "away")})
    F.log("Histórico de", len(clubs), "clubes…")
    hist = club_history(clubs)

    index = []
    for wi, (name, start, games) in enumerate(wins):
        t0 = parse(start)
        gids = {g["id"]: g for g in games}
        club_league = {}
        for g in games:
            for k in ("home", "away"):
                club_league[g[k]["s"]] = g["lg"]
        players, actual, lineup = [], {}, defaultdict(lambda: {"st": [], "bn": []})
        for s in slugs:
            p = raw.get(s)
            if not p or p.get("position") not in F.POS:
                continue
            sc = [x for x in (p.get("so5Scores") or []) if x and x.get("game")]
            inwin = [x for x in sc if x["game"]["id"] in gids]
            if not inwin:
                continue
            x = inwin[-1]  # se jogou 2 vezes na janela, fica o primeiro jogo
            g = gids[x["game"]["id"]]
            pgs = x.get("playerGameStats") or {}
            team = (pgs.get("anyTeam") or {}).get("slug")
            if team not in (g["home"]["s"], g["away"]["s"]):
                team = (p.get("activeClub") or {}).get("slug")
            if team not in (g["home"]["s"], g["away"]["s"]):
                continue
            before = [y for y in sc if parse(y["game"]["date"]) < t0][:15]
            q = dict(p, so5Scores=before, anyFutureGameStats=[], activeInjuries=[], activeSuspensions=[], activeClub={"slug": team})
            sm = F.summarize(q, defaultdict(float))
            sr = sm["sr"]
            sm["ps"] = "STARTER" if sr >= .8 else "REGULAR" if sr >= .5 else "SUPER_SUBSTITUTE" if sr >= .2 else "SUBSTITUTE" if sr > 0 else "NOT_PLAYING"
            sm["c"] = team
            players.append(sm)
            actual[f'{s}@{g["id"]}'] = round(x.get("score") or 0, 1)
            side = "home" if team == g["home"]["s"] else "away"
            if pgs.get("gameStarted"):
                lineup[(g["id"], side)]["st"].append(s)
            elif pgs.get("minsPlayed"):
                lineup[(g["id"], side)]["bn"].append(s)
        if not players:
            continue
        priors = F.finalize_rates(players)
        F.pen_shares(players)
        past = {c: [g for g in sorted(v, key=lambda g: g["date"], reverse=True) if parse(g["date"]) < t0][:10] for c, v in hist.items()}
        teams = F.team_profiles(past, club_league, {})
        known = {p["s"] for p in players}
        gal = [c for c in cards if c[1] in known]
        for variant in ("antes", "onzes"):
            gl = json.loads(json.dumps(games))
            if variant == "onzes":
                for g in gl:
                    lu = {side: lineup[(g["id"], side)] for side in ("home", "away") if (g["id"], side) in lineup}
                    if lu:
                        g["lu"] = lu
            data = {"generatedAt": start, "oddsAt": None, "set": {"slug": st["slug"], "name": st["name"]},
                    "editions": F.CFG["editions"], "groups": F.GROUPS, "priors": priors or live["priors"],
                    "rules": live["rules"], "teams": teams, "games": gl, "players": players,
                    "galleries": {USER: gal}, "actual": actual}
            fn = f"w{wi}_{variant}.json"
            json.dump(data, open(os.path.join(OUTDIR, fn), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
            index.append({"file": fn, "name": name, "variant": variant, "games": len(games), "players": len(players)})
        F.log(f"  {name}: {len(players)} jogadores da galeria com jogo, {len(gal)} cartas")
    json.dump(index, open(os.path.join(OUTDIR, "index.json"), "w"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
