"""Moteur de direction Bitcoin.

Chaque semestre depuis 2016, le moteur choisit ses 5 indicateurs avec le passé
seulement (écart de 90 jours avant la date du choix), puis chacun vote. Le score va
de -1 (vents contraires) à +1 (vents favorables). Les pourcentages publiés viennent
de ces votes, faits sans voir le futur. Ce n'est ni un prix cible, ni un conseil.
"""
import datetime, json, sys, time, urllib.request
import numpy as np
import pandas as pd

HORIZONS = (90, 30)
NB = 5
SEUIL = 0.2
YAHOO = {"nasdaq": "%5EIXIC", "sp500": "%5EGSPC", "dollar": "DX-Y.NYB", "or": "GC%3DF", "vix": "%5EVIX",
         "taux10": "%5ETNX", "taux3m": "%5EIRX", "petrole": "CL%3DF", "cuivre": "HG%3DF", "hyg": "HYG", "tlt": "TLT"}
CM = ("PriceUSD,CapMVRVCur,AdrActCnt,FeeTotNtv,FlowInExNtv,FlowOutExNtv,HashRate,IssTotUSD,"
      "SplyExNtv,SplyCur,TxCnt,volume_reported_spot_usd_1d")
NOMS = {"tendance_200j": "Prix contre sa moyenne de 200 jours", "croix_50_200": "Moyenne 50 jours contre 200 jours",
        "elan_30j": "Élan du prix sur 30 jours", "elan_90j": "Élan du prix sur 90 jours", "elan_365j": "Élan du prix sur un an",
        "valeur_mvrv": "Prix contre coût moyen des détenteurs", "puell": "Revenu des mineurs",
        "adresses": "Adresses actives", "transactions": "Nombre de transactions", "frais": "Activité du réseau (frais payés)",
        "hachage": "Puissance de calcul", "flux_plateformes": "Bitcoins envoyés vers les plateformes",
        "reserves_plateformes": "Réserves des plateformes", "volume": "Volume échangé", "fed_6mois": "Taux de la Fed (6 mois)",
        "nasdaq_90j": "Nasdaq (90 jours)", "sp500_90j": "Bourse américaine (90 jours)", "dollar_90j": "Dollar américain (90 jours)",
        "or_90j": "Or (90 jours)", "petrole_90j": "Pétrole (90 jours)", "cuivre_90j": "Cuivre (90 jours)",
        "hyg_90j": "Goût du risque des investisseurs", "tlt_90j": "Obligations longues (90 jours)",
        "vix": "Nervosité de la bourse (VIX)", "taux10_90j": "Taux 10 ans (90 jours)",
        "courbe_taux": "Écart taux longs et courts", "stablecoins_90j": "Stablecoins créés (90 jours)",
        "wikipedia": "Curiosité du public (Wikipédia)", "peur_avidite": "Peur et avidité"}


def lire(url):
    for essai in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception:
            if essai == 3:
                raise
            time.sleep(5 * (essai + 1))


def charger():
    lignes = []
    url = ("https://community-api.coinmetrics.io/v4/timeseries/asset-metrics?assets=btc&frequency=1d"
           f"&start_time=2010-07-18&page_size=10000&metrics={CM}")
    while url:
        d = lire(url)
        lignes += d["data"]
        url = d.get("next_page_url")
    cm = pd.DataFrame(lignes)
    cm.index = pd.to_datetime(cm.time.str[:10])
    D = cm[CM.split(",")].apply(pd.to_numeric)
    fin = int(time.time())
    for nom, sym in YAHOO.items():
        r = lire(f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?interval=1d&period1=1262304000&period2={fin}")["chart"]["result"][0]
        s = pd.Series(r["indicators"]["quote"][0]["close"], index=pd.to_datetime(r["timestamp"], unit="s").normalize(), dtype=float).dropna()
        D[nom] = s[~s.index.duplicated(keep="last")].reindex(D.index).ffill(limit=6)
        time.sleep(1)
    jour = datetime.datetime.now(datetime.timezone.utc).date().isoformat()
    f = lire(f"https://markets.newyorkfed.org/api/rates/unsecured/effr/search.json?startDate=2010-01-01&endDate={jour}")["refRates"]
    s = pd.Series({pd.Timestamp(x["effectiveDate"]): x.get("targetRateTo") or x.get("percentRate") for x in f}).sort_index().astype(float)
    D["fed"] = s.reindex(D.index).ffill(limit=6)
    s = pd.Series({pd.to_datetime(int(x["date"]), unit="s"): x["totalCirculatingUSD"].get("peggedUSD", np.nan)
                   for x in lire("https://stablecoins.llama.fi/stablecoincharts/all")})
    D["stable"] = s.reindex(D.index)
    w = lire("https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/en.wikipedia/all-access/user/Bitcoin/daily/20150701/" + jour.replace("-", ""))
    D["wiki"] = pd.Series({pd.Timestamp(x["timestamp"][:8]): x["views"] for x in w["items"]}).reindex(D.index)
    s = pd.Series({pd.to_datetime(int(x["timestamp"]), unit="s").normalize(): float(x["value"])
                   for x in lire("https://api.alternative.me/fng/?limit=0")["data"]})
    D["fng"] = s[~s.index.duplicated()].reindex(D.index)
    return D


def indicateurs(D):
    p, F = D.PriceUSD, {}
    lr = lambda s, n: np.log(s.clip(lower=1e-9)).diff(n)
    rap = lambda s, a, b: np.log(s.rolling(a).mean() / s.rolling(b).mean())
    F["tendance_200j"] = np.log(p / p.rolling(200).mean())
    F["croix_50_200"] = rap(p, 50, 200)
    F["elan_30j"], F["elan_90j"], F["elan_365j"] = lr(p, 30), lr(p, 90), lr(p, 365)
    F["valeur_mvrv"] = np.log(D.CapMVRVCur)
    F["puell"] = np.log(D.IssTotUSD / D.IssTotUSD.rolling(365).mean())
    F["adresses"], F["transactions"] = rap(D.AdrActCnt, 30, 365), rap(D.TxCnt, 30, 365)
    F["frais"], F["hachage"] = rap(D.FeeTotNtv, 30, 365), rap(D.HashRate, 30, 60)
    F["flux_plateformes"] = (D.FlowInExNtv - D.FlowOutExNtv).rolling(30).sum() / D.SplyCur
    F["reserves_plateformes"] = lr(D.SplyExNtv, 90)
    F["volume"] = rap(D.volume_reported_spot_usd_1d, 30, 365)
    F["fed_6mois"] = D.fed.ffill().diff(182)
    for k in ("nasdaq", "sp500", "dollar", "or", "petrole", "cuivre", "hyg", "tlt"):
        F[k + "_90j"] = lr(D[k].ffill(), 90)
    F["vix"], F["taux10_90j"] = D.vix.ffill(), D.taux10.ffill().diff(90)
    F["courbe_taux"] = (D.taux10 - D.taux3m).ffill()
    F["stablecoins_90j"] = lr(D.stable.ffill(), 90)
    F["wikipedia"], F["peur_avidite"] = rap(D.wiki, 30, 365), D.fng.rolling(7).mean()
    return pd.DataFrame(F).shift(1)  # on n'utilise que ce qui était connu la veille


def auc(x, y):
    r = pd.Series(x).rank().values
    n1 = y.sum()
    n0 = len(y) - n1
    return (r[y].sum() - n1 * (n1 + 1) / 2) / (n1 * n0) if n1 and n0 else 0.5


def voter(F, futur, h):
    S, choix = pd.Series(index=F.index, dtype=float), []
    for t in pd.date_range("2016-01-01", F.index[-1], freq="6MS"):
        passe = F.index < t - pd.Timedelta(days=h + 1)
        notes = []
        for c in F:
            z = pd.DataFrame({"x": F.loc[passe, c], "y": futur[passe]}).dropna()
            if len(z) < 700:
                continue
            m = len(z) // 2
            a = auc(z.x[:m].values, (z.y[:m] > 0).values) - 0.5
            b = auc(z.x[m:].values, (z.y[m:] > 0).values) - 0.5
            if a * b > 0:  # même sens dans les deux moitiés du passé
                notes.append((min(abs(a), abs(b)), c, int(np.sign(a))))
        notes = sorted(notes, reverse=True)[:NB]
        cur = (F.index >= t) & (F.index < t + pd.DateOffset(months=6))
        votes = {}
        for _, c, s in notes:
            ref = np.sort(F.loc[passe, c].dropna().values)
            v = F.loc[cur, c]
            votes[c] = (s * (np.searchsorted(ref, v.values) / len(ref) - 0.5) * 2).round(4)
            votes[c][v.isna().values] = np.nan
        votes = pd.DataFrame(votes, index=F.index[cur])
        S[cur] = votes.mean(axis=1)
        choix = [{"cle": c, "nom": NOMS[c], "sens": s} for _, c, s in notes]
    for x in choix:
        x["vote"] = round(float(votes[x["cle"]].dropna().iloc[-1]), 2)
        x["valeur"] = round(float(F[x["cle"]].dropna().iloc[-1]), 4)
    return S, choix


def zone(s):
    return "plus" if s > SEUIL else "moins" if s < -SEUIL else "neutre"


def bilan(S, futur, h):
    z = pd.DataFrame({"s": S, "f": futur}).dropna()
    z["zone"] = z.s.map(zone)
    rng, out = np.random.default_rng(0), {}
    n, blocs = len(z), []
    for _ in range(1000):  # rééchantillonnage par blocs de h jours
        d = rng.integers(0, n - h, n // h + 1)
        blocs.append(np.concatenate([np.arange(k, k + h) for k in d])[:n])
    up, zs = (z.f > 0).values, z.zone.values
    for q in ("plus", "neutre", "moins"):
        m = zs == q
        tir = [up[b][zs[b] == q].mean() for b in blocs if (zs[b] == q).sum() > 20]
        suite = pd.Series(m).astype(int)
        out[q] = {"hausse": round(100 * up[m].mean()), "bas": round(100 * np.percentile(tir, 5)), "haut": round(100 * np.percentile(tir, 95)),
                  "mediane": round(100 * (np.exp(z.f[m].median()) - 1), 1), "jours": int(m.sum()),
                  "periodes": max(1, round(int(m.sum()) / h)), "episodes": int(suite.diff().eq(1).sum() + suite.iloc[0])}
    return {"base": round(100 * up.mean()), "auc": round(float(auc(z.s.values, up)), 2), "zones": out,
            "debut": str(z.index[0].date()), "fin": str(z.index[-1].date())}


def position_calme(S, p):
    """Entre quand l'avis est favorable, sort quand il passe sous zéro, et reste dehors sous la moyenne de 200 jours.
    Écrite avant le test du 29 déc. 2026, pour réduire les allers-retours et leurs frais."""
    dedans, out = False, []
    for s in S.reindex(p.index):
        if s == s:
            dedans = s > SEUIL if not dedans else s >= 0
        out.append(dedans)
    haut = (p > p.rolling(200).mean()).shift(1, fill_value=False)
    return pd.Series(out, p.index).astype(float) * haut


def argent(position, p, debut, frais=0.01):
    """100 $ placés selon la position de la veille, 1 % de frais par mouvement."""
    r = p.pct_change()
    pos = position.shift(1).fillna(0)[debut:]
    r = r[debut:]
    suivre = (1 + pos * r - pos.diff().abs().fillna(pos.iloc[0]) * frais).cumprod()
    garder = (1 + r).cumprod()
    chute = lambda e: round(100 * float((e / e.cummax()).min() - 1))
    return {"debut": str(r.index[0].date()), "suivre": round(100 * float(suivre.iloc[-1])), "garder": round(100 * float(garder.iloc[-1])),
            "chute_suivre": chute(suivre), "chute_garder": chute(garder), "investi": round(100 * float(pos.mean())),
            "mouvements": int(pos.diff().abs().fillna(pos.iloc[0]).sum())}


def zones_cycle(D, p):
    """Score de 0 (creux) à 100 (sommet) : moyenne de 5 mesures, chacune classée contre ses 4 dernières années."""
    X = pd.DataFrame({
        "Prix contre coût moyen des détenteurs": np.log(D.CapMVRVCur.ffill(limit=3)),
        "Prix contre sa moyenne de 200 semaines": np.log(p / p.rolling(1400, min_periods=700).mean()),
        "Revenu des mineurs": np.log(D.IssTotUSD.ffill(limit=3) / D.IssTotUSD.rolling(365, min_periods=360).mean()),
        "Recul depuis le record": np.log(p / p.cummax()),
        "Prix contre sa moyenne d'un an": np.log(p / p.rolling(365).mean())}).shift(1)
    P = pd.DataFrame({c: X[c].rolling(1461, min_periods=700).rank(pct=True) * 100 for c in X})
    Z = P.mean(axis=1, skipna=False).dropna()
    bas, haut = 15, 85
    etat = "creux" if Z.iloc[-1] < bas else "sommet" if Z.iloc[-1] > haut else "milieu"
    suites = {}
    for h in (7, 30, 90, 365):
        f = (p.shift(-h) / p - 1).reindex(Z.index)
        t = pd.DataFrame({"z": Z, "f": f}).dropna()
        ligne = {"base": round(100 * float((t.f > 0).mean()))}
        for nom, m in (("creux", t.z < bas), ("milieu", (t.z >= bas) & (t.z <= haut)), ("sommet", t.z > haut)):
            ligne[nom] = [round(100 * float((t.f[m] > 0).mean())), round(100 * float(t.f[m].median()))]
        suites[str(h)] = ligne

    def entrees(masque, pire):
        """Regroupe les passages séparés de moins de 180 jours ; mesure ce qui a suivi l'entrée."""
        out, jours = [], Z.index[masque]
        debut = prec = None
        for j in jours:
            if debut is None or (j - prec).days > 180:
                debut = j
                suite = p[j:j + pd.Timedelta(days=365)]
                ext = suite.min() if pire == "min" else suite.max()
                an = p.get(j + pd.Timedelta(days=365))
                out.append({"date": str(j.date()), "prix": round(float(p[j])), "extreme": round(100 * (float(ext / p[j]) - 1)),
                            "jours": int((suite.idxmin() if pire == "min" else suite.idxmax()).toordinal() - j.toordinal()),
                            "un_an": None if an is None else round(100 * (float(an / p[j]) - 1))})
            prec = j
        return out
    return {"score": round(float(Z.iloc[-1])), "etat": etat, "date": str(Z.index[-1].date()),
            "mesures": [[c, round(float(P[c].dropna().iloc[-1]))] for c in P], "suites": suites,
            "creux": entrees(Z < bas, "min"), "sommets": entrees(Z > haut, "max")}


def histoire(D, p):
    """Sommets et creux de chaque cycle, et ce qui suit quand le détenteur moyen est à perte."""
    bornes = [("2011-05-15", "2012-06-01"), ("2013-11-15", "2016-01-01"), ("2017-12-01", "2019-06-01"), ("2021-10-15", "2023-06-01"), ("2025-09-15", "2028-12-31")]
    C = []
    for a, b in bornes:
        q = p[a:b]
        haut = q.idxmax()
        bas = q[haut:].idxmin()
        C.append({"haut": str(haut.date()), "prix_haut": round(float(p[haut])), "bas": str(bas.date()), "prix_bas": round(float(p[bas])),
                  "chute": round(100 * (float(p[bas] / p[haut]) - 1)), "jours_chute": (bas - haut).days})
    for x, y in zip(C, C[1:]):
        x["jours_montee"] = (pd.Timestamp(y["haut"]) - pd.Timestamp(x["bas"])).days
        x["fois"] = round(y["prix_haut"] / p[pd.Timestamp(x["bas"])], 1 if y["prix_haut"] / p[pd.Timestamp(x["bas"])] < 100 else 0)
    m = D.CapMVRVCur.ffill(limit=3).shift(1)
    perte = {}
    for h in (7, 30, 90, 365):
        t = pd.DataFrame({"m": m, "f": p.shift(-h) / p - 1}).dropna()["2011-06":]
        g = t.f[t.m < 1]
        perte[str(h)] = [round(100 * float((g > 0).mean())), round(100 * float((t.f > 0).mean())), round(100 * float(g.median()))]
    v = D.CapMVRVCur.dropna()
    r = D.SplyExNtv.dropna()
    return {"cycles": C, "perte": perte, "mvrv": round(float(v.iloc[-1]), 2), "mvrv_date": str(v.index[-1].date()),
            "jours_a_perte": int((v[C[-1]["haut"]:] < 1).sum()), "reserves": round(float(r.iloc[-1])), "reserves_90j": round(100 * (float(r.iloc[-1] / r.iloc[-91]) - 1), 1)}


def deux_cles(D, p):
    """Clé 1 : le détenteur moyen a été à perte dans les 180 derniers jours.
    Clé 2 : l'argent investi (valeur de chaque bitcoin à son dernier déplacement) recommence à monter sur 30 jours,
    après être sorti plus de 60 % des 120 jours d'avant."""
    m = D.CapMVRVCur.ffill(limit=3)
    argent = (p * D.SplyCur.ffill(limit=3) / m).dropna()["2011-01":]
    g = argent / argent.shift(30) - 1
    perte = (m < 1).reindex(g.index)
    c1 = perte.rolling(180, min_periods=1).max() > 0
    c = c1 & (g > 0) & (g.shift(1) <= 0) & ((g < 0).rolling(120).mean().shift(1) > .6)
    fois, dernier = [], None
    for d in c.index[c.values]:
        if dernier is None or (d - dernier).days >= 180:
            dernier, an = d, p[d:d + pd.Timedelta(days=365)]
            fini = len(an) > 365
            creux = p[d - pd.Timedelta(days=900):d]
            creux = creux[creux.idxmax():]
            fois.append({"date": str(d.date()), "prix": round(float(p[d]), 1 if p[d] < 100 else 0), "creux": round(float(creux.min()), 1 if creux.min() < 100 else 0),
                         "pire": round(100 * (float(an.min() / p[d]) - 1)), "un_an": round(100 * (float(an.iloc[-1] / p[d]) - 1)) if fini else None})
    return {"cle1": bool(c1.iloc[-1]), "cle2": bool(g.iloc[-1] > 0), "date": str(g.index[-1].date()), "jours_perte": int(perte.iloc[-180:].sum()), "a_perte": bool(perte.iloc[-1]), "cout": round(float((p / m).dropna().iloc[-1])),
            "flux30": round(100 * float(g.iloc[-1]), 1), "milliards30": round(float(argent.iloc[-1] - argent.iloc[-31]) / 1e9), "serie": [round(100 * float(x), 1) for x in g.iloc[-90:]], "fois": fois}


def signaux(p):
    """Ce qui a suivi les fins de journée au plus bas ou au plus haut de 30 jours, depuis 2018, selon la tendance."""
    haut = p > p.rolling(200).mean()
    mois = p.rolling(31, center=True)
    R = {}
    for nom, s, vrai in (("bas", p == p.rolling(30).min(), p / mois.min() - 1), ("haut", p == p.rolling(30).max(), 1 - p / mois.max())):
        for tend, t in (("hausse", haut), ("baisse", ~haut)):
            jours, dernier = [], None
            for d in p.index[(s & t).values]:
                if d >= pd.Timestamp("2018-01-01") and (dernier is None or (d - dernier).days >= 14):
                    jours.append(d)
                    dernier = d
            r = {"n": len(jours), "pres": round(100 * float((vrai[jours].dropna() < 0.03).mean()))}
            for h in (7, 30):
                f = (p.shift(-h) / p - 1)["2018":]
                r[f"j{h}"] = [round(100 * float((f[jours].dropna() > 0).mean())), round(100 * float((f[t["2018":]].dropna() > 0).mean()))]
            R[f"{nom}_{tend}"] = r
    return R


def risque(p):
    """Pire mois à prévoir : 10 000 mois de 30 jours rejoués par blocs de 10 jours tirés des 2 dernières années."""
    r = p.pct_change().dropna().values[-730:]
    idx = (np.random.default_rng(0).integers(0, len(r), (10000, 3))[:, :, None] + np.arange(10)).reshape(10000, 30) % len(r)
    f = np.prod(1 + r[idx], axis=1) - 1
    q5 = np.quantile(f, .05)
    return {"un_sur_20": round(100 * float(q5)), "moyenne_pire": round(100 * float(f[f <= q5].mean())), "un_sur_100": round(100 * float(np.quantile(f, .01)))}


def journal(sortie):
    """Un avis par jour, écrit avant de connaître la suite. Noté 90 jours plus tard."""
    try:
        with open("data/journal.json", encoding="utf-8") as f:
            J = json.load(f)
    except FileNotFoundError:
        J = []
    h = sortie["horizons"]["90"]
    J = [x for x in J if "cycle" in x or x["date"] != sortie["prix_date"]]
    if not any(x["date"] == sortie["prix_date"] for x in J):
        J.append({"date": sortie["prix_date"], "prix": sortie["prix"], "score": h["score"], "zone": h["zone"], "chance": h["zones"][h["zone"]]["hausse"],
                  "cycle": sortie["cycle"]["score"], "etat_cycle": sortie["cycle"]["etat"]})
    return J


def main():
    D = charger()
    dernier = D.dollar.last_valid_index()
    F = indicateurs(D)
    p = D.PriceUSD.dropna()
    lp = np.log(D.PriceUSD)
    sortie = {"maj": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="minutes"),
              "prix_date": str(p.index[-1].date()), "prix": round(float(p.iloc[-1]), 2), "dollar_date": str(dernier.date()), "horizons": {}}
    for h in HORIZONS:
        futur = lp.shift(-h) - lp
        S, choix = voter(F, futur, h)
        s = S.dropna()
        sortie["horizons"][str(h)] = {"score": round(float(s.iloc[-1]), 2), "zone": zone(s.iloc[-1]), "votes": choix, **bilan(S, futur, h)}
        if h == 90:
            vif, calme = (S.reindex(p.index) > SEUIL).astype(float), position_calme(S, p)
            sortie["argent"] = [argent(vif, p, d) for d in ("2016-01-01", "2022-01-01")]
            sortie["calme"] = {"dedans": bool(calme.iloc[-1]), "essais": [argent(calme, p, d) for d in ("2016-01-01", "2022-01-01")]}
            hebdo = pd.DataFrame({"p": p, "s": S}).loc["2016":].dropna().iloc[::-7][::-1]
            sortie["historique"] = [[str(i.date()), round(float(a)), round(float(b), 2)] for i, a, b in hebdo.itertuples()]
    m50, m200 = p.rolling(50).mean().iloc[-1], p.rolling(200).mean().iloc[-1]
    au, cr = p.iloc[-1] > m200, m50 > m200
    sortie["regime"] = {"etat": "haussier" if au and cr else "baissier" if not au and not cr else "transition",
                        "ecart_200j": round(100 * (float(p.iloc[-1] / m200) - 1), 1)}
    an = p.resample("YE").last().pct_change().dropna()
    sortie["annees"] = [[int(i.year), round(100 * v)] for i, v in an.items()]
    sortie["cycle"] = zones_cycle(D, p)
    sortie["histoire"] = histoire(D, p)
    sortie["cles"] = deux_cles(D, p)
    sortie["signaux"] = signaux(p)
    sortie["risque"] = risque(p)
    J = journal(sortie)
    for x in J:  # note les avis vieux de 90 jours
        fin = pd.Timestamp(x["date"]) + pd.Timedelta(days=90)
        if "monte" not in x and fin in p.index:
            x["prix_90j"] = round(float(p[fin]), 2)
            x["monte"] = bool(p[fin] > x["prix"])
    with open("data/journal.json", "w", encoding="utf-8") as f:
        json.dump(J, f, ensure_ascii=False, indent=0)
    notes = [x for x in J if "monte" in x]
    sortie["journal"] = {"avis": len(J), "depuis": J[0]["date"], "notes": len(notes),
                         "bilan": {z: [sum(x["monte"] for x in notes if x["zone"] == z), sum(x["zone"] == z for x in notes)] for z in ("plus", "neutre", "moins")}}
    with open("data/moteur.json", "w", encoding="utf-8") as f:
        json.dump(sortie, f, ensure_ascii=False, separators=(",", ":"))
    print(json.dumps({k: sortie[k] for k in ("prix_date", "prix", "signaux", "journal")}, ensure_ascii=False))


if __name__ == "__main__":
    sys.exit(main())
