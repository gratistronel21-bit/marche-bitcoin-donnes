"""Prévisions Bitcoin depuis le début (juillet 2010), une fois par jour.

Jugées semaine par semaine depuis 2014, avec le passé seulement. Deux périodes : 2014-2020 pour choisir, 2021 à
aujourd'hui pour vérifier. Essais du 29 déc. 2026 : 5 façons de prévoir puis 14 pistes de direction, 4 échéances,
et 10 façons de mesurer la nervosité. Le nombre d'essais est publié avec le résultat.
  habitude   : ce que le Bitcoin a fait dans les 4 dernières années, ajusté à sa nervosité d'un an ;
  semaines200: les jours passés où le prix était aussi loin de sa moyenne de 200 semaines ;
  baisses    : les jours passés avec un recul, une durée depuis le record et un rebond semblables ;
  semblables : les jours passés qui ressemblent sur 6 mesures.
Chaque prévision du jour est écrite dans data/previsions_journal.json et notée à son échéance.
Description de probabilités passées : ni prix cible, ni conseil."""
import datetime, json, os, time, urllib.request
import numpy as np
import pandas as pd

HORIZONS, Q = (7, 30, 90, 365), np.array([.05, .1, .25, .5, .75, .9, .95])
METHODES = ("habitude", "semaines200", "baisses", "semblables")
VOISINS, JUGE, COUPE, ESSAIS = 150, "2014-01-01", "2021-01-01", 19
SOMMETS = ("2011-06-08", "2013-11-29", "2017-12-16", "2021-11-08")


def prix():
    url = "https://community-api.coinmetrics.io/v4/timeseries/asset-metrics?assets=btc&frequency=1d&start_time=2010-07-18&page_size=10000&metrics=PriceUSD"
    L = []
    while url:
        for essai in range(4):
            try:
                d = json.loads(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=60).read())
                break
            except Exception:
                if essai == 3:
                    raise
                time.sleep(5 * (essai + 1))
        L += d["data"]
        url = d.get("next_page_url")
    p = pd.Series({pd.Timestamp(x["time"][:10]): float(x["PriceUSD"]) for x in L if x.get("PriceUSD")}).sort_index()
    return p.asfreq("D").ffill()


def mesures(p):
    """Tout est connu à la clôture du jour même."""
    lp = np.log(p)
    r = lp.diff()
    haut = p.cummax()
    dernier = pd.Series(np.where(p >= haut, np.arange(len(p)), np.nan), p.index).ffill()
    creux = p.groupby(dernier).cummin()
    X = pd.DataFrame({"recul": np.log(p / haut), "jours": np.log1p(np.arange(len(p)) - dernier), "rebond": np.log(p / creux),
                      "m30": lp.diff(30), "m90": lp.diff(90), "m365": lp.diff(365), "moy200": lp - np.log(p.rolling(200).mean()),
                      "nerf": np.log(r.rolling(90).std()),
                      "s200": lp - np.log(p.rolling(1400, min_periods=700).mean())})
    return X, r.rolling(365).std()


GROUPES = {"semaines200": ["s200"], "baisses": ["recul", "jours", "rebond"], "semblables": ["recul", "m30", "m90", "m365", "moy200", "nerf"]}


def prevoir(i, h, X, nerf, lp):
    """Répartition des rendements à h jours vus du jour i. Rien après i n'est lu."""
    fin = i - h  # dernier jour dont la suite est déjà connue
    ok = np.arange(fin + 1)
    z = (lp[ok + h] - lp[ok]) / (nerf[ok] * np.sqrt(h))
    out = {}
    base = np.isfinite(z)
    out["habitude"] = z[-1461:][base[-1461:]]
    for nom, col in GROUPES.items():
        V = X[nom]
        b = base & np.isfinite(V[ok]).all(1)
        A = V[ok][b]
        d = (((A - V[i]) / (A.std(0) + 1e-9)) ** 2).sum(1)
        out[nom] = z[b][np.argsort(d, kind="stable")[:VOISINS]]
    s = nerf[i] * np.sqrt(h)
    R = {k: np.quantile(v, Q) * s for k, v in out.items()}
    H = {k: float((v > 0).mean()) for k, v in out.items()}
    return R, H


def auc(x, y):
    r = pd.Series(x).rank().values
    a, b = y.sum(), (~y).sum()
    return float((r[y].sum() - a * (a + 1) / 2) / (a * b)) if a and b else .5


def note(c, up, h):
    """Qualité du classement (0,5 = pile ou face) et part des décalages dans le temps qui font aussi bien."""
    a, m = auc(c, up), max(8, h // 7)
    faux = [auc(np.roll(c, k), up) >= a for k in range(m, len(c) - m, max(1, len(c) // 400))]
    return round(a, 2), round(100 * float(np.mean(faux)))


def corriger(q, c, vrai, h):
    """L'équation qui se corrige. Réglages fixés avant le test, jamais retouchés.
    Poids :   w = exp(-2 x erreur passée de la méthode / erreur passée de l'habitude), puis somme ramenée à 1.
    Largeur : après chaque résultat connu, L = L x exp(0,05 x (raté - 0,20)) ; raté vaut 1 si le prix est sorti de la fourchette.
    Une erreur ne compte qu'à son échéance (h jours plus tard). Rend une ligne de plus : la prévision du jour."""
    n, k, att = len(q[METHODES[0]]), len(METHODES), -(-h // 7)
    Qm, Cm = np.stack([q[m] for m in METHODES]), np.stack([c[m] for m in METHODES])
    e = np.pad(vrai, (0, n - len(vrai)), constant_values=np.nan)[None, :, None] - Qm
    E = np.maximum(Q * e, (Q - 1) * e).mean(2)
    som, nb, larg, sq, sc, W = np.zeros(k), 0, 1.0, np.zeros((n, len(Q))), np.zeros(n), np.full(k, 1 / k)
    for i in range(n):
        j = i - att
        if j >= 0 and j < len(vrai):
            som, nb = som * .995 + E[:, j], nb + 1  # l'ancien s'oublie lentement
            rate = not sq[j, 1] <= vrai[j] <= sq[j, 5]
            larg *= float(np.exp(.05 * (rate - .2)))
            W = np.exp(-2 * som / som[0] * min(nb, 104) / 26)
            W /= W.sum()
        m = W @ Qm[:, i]
        sq[i], sc[i] = m[3] + larg * (m - m[3]), W @ Cm[:, i]
    return sq, sc, {m: round(100 * float(w)) for m, w in zip(METHODES, W)}, round(larg, 2)


def juger(p, X, nerf, lp):
    J, brut = {}, {}
    for h in HORIZONS:
        jours = np.arange(p.index.get_loc(pd.Timestamp(JUGE)), len(p) - h, 7)
        attente = np.arange(jours[-1] + 7, len(p) - 1, 7)  # semaines dont la suite n'est pas encore connue
        T = [prevoir(i, h, X, nerf, lp) for i in np.r_[jours, attente, len(p) - 1]]
        vrai = lp[jours + h] - lp[jours]
        tq, tc = ({m: np.array([t[k][m] for t in T]) for m in METHODES} for k in (0, 1))
        tq["corrigee"], tc["corrigee"], W, larg = corriger(tq, tc, vrai, h)
        up, d = vrai > 0, p.index[jours]
        P = {"choix": d < pd.Timestamp(COUPE) - pd.Timedelta(days=h), "verif": d >= pd.Timestamp(COUPE)}
        L, ref = {}, None
        for m in (*METHODES, "corrigee"):
            q, c = tq[m][:len(jours)], tc[m][:len(jours)]
            e = vrai[:, None] - q
            perte = np.maximum(Q * e, (Q - 1) * e).mean(1)
            ref = perte if ref is None else ref
            L[m] = {k: dict(zip(("note", "hasard"), note(c[g], up[g], h)), precision=round(100 * float(1 - perte[g].mean() / ref[g].mean())),
                            dans80=round(100 * float(((vrai >= q[:, 1]) & (vrai <= q[:, 5]))[g].mean())),
                            juste=round(100 * float(((c > .5) == up)[g].mean())), base=round(100 * float(up[g].mean()))) for k, g in P.items()}
            brut[h, m] = pd.Series(c, d)
        J[str(h)] = {"semaines": len(jours), "separes": int((len(p) - jours[0]) / h), "poids": W, "largeur": larg, "methodes": L}
        brut[h, "jour"] = ({m: tq[m][-1] for m in tq}, {m: tc[m][-1] for m in tc})
    return J, brut


def avec_moteur(brut, p, lp):
    """Le projet 2 aide-t-il le moteur de direction (projet 1) à 90 jours ? Mêmes semaines, deux périodes."""
    try:
        with open("data/moteur.json", encoding="utf-8") as f:
            H = json.load(f)["historique"]
    except (OSError, KeyError):
        return None
    S = pd.Series({pd.Timestamp(a): c for a, _, c in H})
    f = pd.Series(lp, p.index)
    T = pd.DataFrame({"moteur": S, "prev": brut[90, "semaines200"].reindex(p.index).ffill(limit=6).reindex(S.index), "f": (f.shift(-90) - f).reindex(S.index)}).dropna()
    rang = lambda s: s.expanding(26).rank(pct=True)  # rang dans le passé seulement
    T["ensemble"] = rang(T.moteur) + rang(T.prev)
    T = T.dropna()
    out = {}
    for k, g in (("choix", T.index < "2020-10-01"), ("verif", T.index >= COUPE), ("tout", T.index > "2000")):
        y = (T.f[g] > 0).values
        out[k] = {c: round(auc(T[c][g].values, y), 2) for c in ("moteur", "prev", "ensemble")}
    out["branche"] = all(out[k]["ensemble"] > out[k]["moteur"] for k in ("choix", "verif"))
    return out


def chemins(p):
    """La suite des anciens cycles, à partir du même nombre de jours après leur sommet, ramenée au prix d'aujourd'hui."""
    haut = p.idxmax()
    n, ici = (p.index[-1] - haut).days, float(p.iloc[-1])
    L = []
    for s in SOMMETS:
        s = pd.Timestamp(s)
        q = p[s:]
        L.append({"sommet": str(s.date()), "recul": [round(100 * float(x / q.iloc[0] - 1), 1) for x in q.iloc[:1100:10]],
                  "suite": [round(ici * float(q.iloc[n + k] / q.iloc[n])) for k in range(0, 366, 15)],
                  "un_an": round(100 * float(q.iloc[n + 365] / q.iloc[n] - 1)), "pire": round(100 * float(q.iloc[n:n + 366].min() / q.iloc[n] - 1))})
    q = p[haut:]
    return {"sommet": str(haut.date()), "prix_sommet": round(float(p.max())), "jours": n, "recul": [round(100 * float(x / q.iloc[0] - 1), 1) for x in q.iloc[::10]], "anciens": L}


def mouvements(p, seuil=.3):
    """Toutes les hausses et baisses de 30 % ou plus depuis 2011, sur les clôtures."""
    q = p["2011":]
    L, a, sens = [], (q.index[0], q.iloc[0]), 0  # a = dernier extrême
    for t, v in q.items():
        if sens >= 0 and v > a[1] or sens <= 0 and v < a[1]:
            a = (t, v) if sens else a
        if sens >= 0 and v < a[1] * (1 - seuil) or sens <= 0 and v > a[1] / (1 - seuil):
            L.append(a)
            sens, a = (-1 if v < a[1] else 1), (t, v)
    L.append(a)
    M = [(100 * (y[1] / x[1] - 1), (y[0] - x[0]).days) for x, y in zip(L, L[1:])]
    r = lambda g: {"n": len(g), "taille": round(float(np.median([x[0] for x in g]))), "jours": round(float(np.median([x[1] for x in g]))), "extreme": round(max((x[0] for x in g), key=abs))}
    fini = M[:-1]
    return {"hausses": r([x for x in fini if x[0] > 0]), "baisses": r([x for x in fini if x[0] < 0]), "en_cours": [round(float(M[-1][0])), M[-1][1], str(L[-2][0].date())]}


def regle50(p, frais=.004):
    """La règle du terminal depuis le début : dedans si la clôture dépasse la moyenne de 50 jours ; ordre un jour plus tard."""
    r = p.pct_change()
    pos = (p > p.rolling(50).mean()).astype(float).shift(2).fillna(0)
    s = pos * r - pos.diff().abs().fillna(0) * frais
    out = []
    for a, b in (("2010-10-01", "2013"), ("2014", "2017"), ("2018", "2021"), ("2022", str(p.index[-1].year))):
        o = [f"{a[:4]}-{b}"]
        for x in (s[a:b], r[a:b]):
            e = (1 + x).cumprod()
            o += [round(100 * float(e.iloc[-1] ** (365 / len(x)) - 1)), round(100 * float((e / e.cummax()).min() - 1))]
        out.append(o)
    return out


def boussole(p, s200):
    """À un an : le rang « prix contre moyenne de 200 semaines » (bas = favorable), et ce qui a suivi sous cette moyenne."""
    f = (p.shift(-365) / p - 1).reindex(p.index)
    T = pd.DataFrame({"x": -s200, "f": f})[JUGE:].dropna().iloc[::7]
    out = {}
    for k, g in (("choix", T.index < pd.Timestamp(COUPE) - pd.Timedelta(days=365)), ("verif", T.index >= COUPE)):
        out[k] = dict(zip(("note", "hasard"), note(T.x[g].values, (T.f[g] > 0).values, 365)))
    D = pd.DataFrame({"x": s200, "f": f}).dropna()
    b, h = D[D.x < 0], D[D.x >= 0]
    ep = [t for t, d in zip(b.index, b.index.to_series().diff().dt.days.fillna(999)) if d > 180]
    out |= {"dessous": [round(100 * float((b.f > 0).mean())), round(100 * float(b.f.median())), len(b)], "dessus": [round(100 * float((h.f > 0).mean())), round(100 * float(h.f.median())), len(h)],
            "episodes": [[str(t.date()), round(100 * float(f[t]))] for t in ep], "moyenne": round(float(p.iloc[-1] / np.exp(s200.iloc[-1]))), "ecart": round(100 * float(np.exp(s200.iloc[-1]) - 1)),
            "plus_bas": round(100 * float(np.exp(s200.min()) - 1))}
    return out


def journal(jour, prix_jour, P, p):
    f = "data/previsions_journal.json"
    J = json.load(open(f, encoding="utf-8")) if os.path.exists(f) else []
    if not any(x["d"] == jour for x in J):  # une prévision écrite ne change jamais
        J.append({"d": jour, "prix": prix_jour, "p": {h: [v["hausse"], v["prix"][1], v["prix"][5]] for h, v in P.items()}, "r": {}})
    for x in J:
        for h in x["p"]:
            fin = pd.Timestamp(x["d"]) + pd.Timedelta(days=int(h))
            if h not in x["r"] and fin in p.index:
                x["r"][h] = round(float(p[fin]), 2)
    with open(f, "w", encoding="utf-8") as g:
        json.dump(J, g, separators=(",", ":"))
    B = {}
    for h in P:
        n = [x for x in J if h in x["r"]]
        B[h] = [len(n), sum(x["p"][h][1] <= x["r"][h] <= x["p"][h][2] for x in n), sum((x["p"][h][0] > 50) == (x["r"][h] > x["prix"]) for x in n)]
    return {"depuis": J[0]["d"], "ecrites": len(J), "notees": B}


def main():
    p = prix()
    Xd, nerf = mesures(p)
    X, nerf, lp = {k: Xd[c].values for k, c in GROUPES.items()}, nerf.values, np.log(p.values)
    J, brut = juger(p, X, nerf, lp)
    ici, P = float(p.iloc[-1]), {}
    for h in HORIZONS:
        R, H = brut[h, "jour"]
        # fourchette : la méthode la plus précise de 2014-2020, gardée seulement si elle bat aussi l'habitude depuis 2021
        M = J[str(h)]["methodes"]
        m = max(M, key=lambda k: M[k]["choix"]["precision"])
        m = m if M[m]["choix"]["precision"] > 0 and M[m]["verif"]["precision"] > 0 else "habitude"
        sur = all(M[m][k]["note"] >= .55 and M[m][k]["hasard"] <= 5 for k in ("choix", "verif"))
        P[str(h)] = {"hausse": round(100 * H[m]), "methode": m, "direction_sure": sur, "prix": [round(ici * float(np.exp(a))) for a in R[m]], "avis": {k: round(100 * x) for k, x in H.items()}}
    s200 = Xd.s200
    sortie = {"maj": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="minutes"), "date": str(p.index[-1].date()), "prix": round(ici, 2), "debut": str(p.index[0].date()),
              "jours": len(p), "essais": ESSAIS, "previsions": P, "jugement": J, "moteur": avec_moteur(brut, p, lp), "cycles": chemins(p), "mouvements": mouvements(p), "regle50": regle50(p),
              "boussole": boussole(p, s200),
              "long": [[str(t.date()), float(f"{v:.4g}")] for t, v in p.iloc[::-1].iloc[::14].iloc[::-1].items()]}
    sortie["journal"] = journal(sortie["date"], sortie["prix"], P, p)
    with open("data/previsions.json", "w", encoding="utf-8") as f:
        json.dump(sortie, f, ensure_ascii=False, separators=(",", ":"))
    return sortie


if __name__ == "__main__":
    S = main()
    for h, v in S["jugement"].items():
        print(h, v["semaines"], v["separes"], S["previsions"][h])
        for m, x in v["methodes"].items():
            print("   ", m, x)
    for k in ("moteur", "mouvements", "regle50", "boussole", "journal"):
        print(k, S[k])
    print({k: S["cycles"][k] for k in ("sommet", "prix_sommet", "jours")}, [(a["sommet"], a["un_an"], a["pire"], a["suite"][-1]) for a in S["cycles"]["anciens"]])
