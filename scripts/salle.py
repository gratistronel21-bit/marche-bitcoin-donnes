"""Salle des jugements : des traders (des règles fixes, pas des IA) et un juge.

Chaque trader est investi en Bitcoin (1) ou en argent (0). Il décide avec la clôture, agit le lendemain, paie 1 % par mouvement.
Le juge compare chacun à des faux : ses mêmes entrées et sorties, décalées dans le temps. Pour « approuvé », il faut battre
le MEILLEUR faux de toute la salle 95 fois sur 100 : plus il y a de traders, plus c'est sévère.
Les traders « options » (volatilité implicite du Bitcoin, Deribit) n'ont des données que depuis 2021 : ils sont jugés
sur cette période, contre le meilleur faux de TOUS les traders.
"""
import datetime, json, sys, time
import numpy as np
import pandas as pd
import moteur

DEBUT, FRAIS = "2018-01-01", 0.01
DEBUT_OPTIONS = "2021-07-01"  # la volatilité implicite (DVOL) commence en mars 2021


def tenir(entre, sort):
    """Investi à partir d'un signal d'entrée, jusqu'au signal de sortie."""
    s = pd.Series(np.nan, entre.index)
    s[entre], s[sort] = 1.0, 0.0
    return s.ffill().fillna(0)


def traders(D):
    p = D.PriceUSD.dropna()
    moy = lambda n: p.rolling(n).mean()
    T = {}
    for a, b in ((1, 50), (1, 100), (1, 200), (10, 50), (20, 50), (20, 100), (50, 100), (50, 200), (5, 20), (30, 100)):
        T[f"Moyennes {a} et {b} jours" if a > 1 else f"Prix au-dessus de la moyenne {b} jours"] = (moy(a) > moy(b)).astype(float)
    for n in (7, 14, 30, 60, 90, 120, 180, 270, 365):
        T[f"Élan sur {n} jours"] = (p > p.shift(n)).astype(float)
    for n in (10, 20, 30, 55, 100, 150, 200):
        T[f"Cassure du plus haut de {n} jours"] = tenir(p >= p.rolling(n).max(), p <= p.rolling(max(5, n // 2)).min())
    d = p.diff()
    for n in (7, 14, 21):
        rsi = 100 * d.clip(lower=0).ewm(alpha=1 / n, min_periods=n).mean() / d.abs().ewm(alpha=1 / n, min_periods=n).mean()
        for bas, haut in ((30, 70), (20, 60)):
            T[f"RSI {n} : achète sous {bas}, sort à {haut}"] = tenir(rsi < bas, rsi > haut)
        T[f"RSI {n} au-dessus de 50"] = (rsi > 50).astype(float)
    for n in (20, 50):
        z = (p - moy(n)) / p.rolling(n).std()
        T[f"Bollinger {n} : achète le creux"] = tenir(z < -2, z > 0)
        T[f"Bollinger {n} : suit la sortie par le haut"] = tenir(z > 2, z < 0)
    for a, b, c in ((12, 26, 9), (5, 35, 5), (19, 39, 9)):
        m = p.ewm(span=a).mean() - p.ewm(span=b).mean()
        T[f"MACD {a}-{b}-{c}"] = (m > m.ewm(span=c).mean()).astype(float)
    mvrv = D.CapMVRVCur.reindex(p.index).ffill(limit=3).shift(1)
    for bas, haut in ((1.0, 2.5), (1.2, 3.0)):
        T[f"Coût des détenteurs : achète sous {bas}, sort à {haut}"] = tenir(mvrv < bas, mvrv > haut)
    peur = D.fng.reindex(p.index)
    for bas, haut in ((20, 60), (30, 75)):
        T[f"Peur : achète sous {bas}, sort à {haut}"] = tenir(peur < bas, peur > haut)
    for k in (15, 30, 50, 70):
        chute = p / p.rolling(90).max() - 1
        T[f"Achète après {k} % de chute"] = tenir(chute < -k / 100, chute > -0.05)
    vix = D.vix.reindex(p.index).ffill(limit=6)
    T["VIX : investi quand il est sous 20"] = (vix < 20).astype(float)
    T["VIX : achète la panique (plus de 30), sort sous 20"] = tenir(vix > 30, vix < 20)
    return pd.DataFrame(T), p


def dvol():
    """Volatilité implicite du Bitcoin, clôture quotidienne (Deribit, gratuit, sans clé)."""
    fin, lignes = int(time.time() * 1000), []
    while fin:
        d = moteur.lire("https://www.deribit.com/api/v2/public/get_volatility_index_data?currency=BTC"
                        f"&start_timestamp=1609459200000&end_timestamp={fin}&resolution=1D")["result"]
        lignes += d["data"]
        fin = d.get("continuation")
    s = pd.Series({pd.to_datetime(x[0], unit="ms"): x[4] for x in lignes}, dtype=float).sort_index()
    return s


def traders_options(v, p):
    v = v.reindex(p.index).ffill(limit=3)
    reelle = 100 * np.log(p).diff().rolling(30).std() * np.sqrt(365)
    med, haut = v.rolling(90).median(), v.rolling(365, min_periods=90).quantile(.9)
    T = {"Volatilité implicite calme (sous sa médiane de 90 jours)": (v < med).astype(float),
         "Volatilité implicite en baisse sur 30 jours": (v < v.shift(30)).astype(float),
         "Peur des options : achète le sommet, sort au retour au calme": tenir(v > haut, v < med),
         "Prime de risque positive (implicite au-dessus du réel)": (v > reelle).astype(float),
         "Prime de risque négative (réel au-dessus de l'implicite)": (v < reelle).astype(float),
         "Écrasement de volatilité : achète après -15 % en 7 jours": tenir(v / v.shift(7) < .85, v / v.shift(7) > 1.15)}
    return pd.DataFrame(T)


def juger(T, p, pas=1, debut=DEBUT):
    T = T.copy()
    T["La salle au vote (plus de la moitié)"] = (T.mean(axis=1) > .5).astype(float)
    pos = T.shift(1).fillna(0)[debut:]
    r = p.pct_change()[debut:].values[:, None]
    P, C = pos.values, FRAIS * pos.diff().abs().fillna(pos.iloc[:1]).values
    note = lambda x: x.mean(0) / np.where(x.std(0) > 0, x.std(0), np.inf) * np.sqrt(365)  # jamais investi : 0
    vrai = note(P * r - C)
    faux = np.array([note(np.roll(P, k, 0) * r - np.roll(C, k, 0)) for k in range(60, len(P) - 60, pas)])
    seul = (1 + (faux >= vrai).sum(0)) / (1 + len(faux))
    salle = (1 + (faux.max(1)[:, None] >= vrai).sum(0)) / (1 + len(faux))
    fin = np.cumprod(1 + P * r - C, 0)[-1]
    L = [{"nom": n, "note": round(float(vrai[i]), 2), "cent": round(100 * float(fin[i])), "investi": bool(T[n].iloc[-1]),
          "seul": round(float(seul[i]), 3), "salle": round(float(salle[i]), 3),
          "verdict": "approuvé" if salle[i] < .05 else "à surveiller" if seul[i] < .05 else "refusé"} for i, n in enumerate(T)]
    return {"debut": debut, "date": str(p.index[-1].date()), "faux": len(faux),
            "garder": {"note": round(float(note(r)[0]), 2), "cent": round(100 * float(np.prod(1 + r)))},
            "investis": int(T.iloc[-1, :-1].sum()), "total": T.shape[1] - 1,
            "traders": sorted(L, key=lambda x: -x["note"])}


def main():
    D = pd.read_pickle(sys.argv[1]) if len(sys.argv) > 1 else moteur.charger()
    T, p = traders(D)
    r = juger(T, p)
    try:  # si Deribit ne répond pas, la salle principale est publiée quand même
        O = traders_options(dvol(), p)
        o = juger(pd.concat([T, O], axis=1), p, debut=DEBUT_OPTIONS)
        o["traders"] = [x for x in o["traders"] if x["nom"] in O.columns]
        o["investis"], o["total"] = int(O.iloc[-1].sum()), O.shape[1]
        r["options"] = o
        print("options", o["total"], "traders ; garder", o["garder"])
        for x in o["traders"]:
            print(x)
    except Exception as e:
        print("options non calculées :", e)
    r["maj"] = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="minutes")
    with open("data/salle.json", "w", encoding="utf-8") as f:
        json.dump(r, f, ensure_ascii=False, separators=(",", ":"))
    print(r["total"], "traders,", r["investis"], "investis ; verdicts",
          {v: sum(x["verdict"] == v for x in r["traders"]) for v in ("approuvé", "à surveiller", "refusé")}, "garder", r["garder"])
    for x in r["traders"][:8]:
        print(x)


if __name__ == "__main__":
    main()
