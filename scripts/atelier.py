"""L'atelier : une boucle qui invente des règles, les teste, retient ses erreurs et se corrige seule. FAUX ARGENT seulement.

À chaque heure :
 1. invente jusqu'à 60 règles jamais essayées (moitié au hasard, moitié en modifiant les meilleures) ;
 2. les note sur 2018-2022 (période de choix) ; la banque garde chaque essai, rien n'est refait ;
 3. les meilleures seulement passent la vérification 2022 à fin 2026, avec leurs réglages voisins ;
 4. celles qui passent entrent en STAGE : elles jouent en faux argent sur des jours que personne n'avait vus ;
 5. après 90 jours et 5 ordres, un stagiaire qui bat la championne (note et chute) prend sa place ; une championne
    ne change jamais sur la foi du passé seul, parce qu'à force d'essais le passé finit toujours par flatter quelqu'un.
Prix : Binance, BTC, ETH, SOL. Signal à la clôture, ordre à l'ouverture suivante, 0,4 % par ordre."""
import datetime, itertools, json, math, os, random, sys, time, urllib.request
import numpy as np

API, CRYPTOS, FRAIS = "https://data-api.binance.vision/api/v3/", ("BTC", "ETH", "SOL"), .004
A0, B0, FIN = "2018-08-18", "2022-07-01", "2026-12-28"  # après FIN : jours jamais vus, réservés aux stages
FICHIER, PAR_HEURE, STAGES, JOURS_STAGE = "data/atelier.json", 60, 6, 90
DUREES = (5, 8, 10, 13, 16, 20, 25, 30, 35, 40, 45, 50, 55, 60, 70, 80, 90, 100, 120, 150, 180, 200, 250)
MARGES, CIBLES = (0, 1, 2, 3, 5), (0, 40, 60)  # marge en %, volatilité visée par an (0 = mise pleine)
CHAMPIONNE = "moyenne-50-0-0-0-0"
NOMS = {"moyenne": "Prix au-dessus de la moyenne {a} j", "croix": "Moyenne {a} j au-dessus de {b} j", "lisse": "Moyenne lissée {a} j au-dessus de {b} j",
        "cassure": "Sommet de {a} j, sortie au creux de {b} j", "elan": "Prix plus haut qu'il y a {a} j", "deux": "Au-dessus des moyennes {a} et {b} j"}


def espace():
    L = []
    for f in NOMS:
        paires = [(a, 0) for a in DUREES] if f in ("moyenne", "elan") else [(a, b) for a, b in itertools.product(DUREES, DUREES) if (b < a if f == "cassure" else a < b)]
        L += [f"{f}-{a}-{b}-{m}-{t}-{v}" for (a, b), m, t, v in itertools.product(paires, MARGES if f in ("moyenne", "elan") else (0,), (0, 1), CIBLES)]
    return L


def nom(c):
    f, a, b, m, t, v = c.split("-")
    return NOMS[f].format(a=a, b=b) + (f", marge {m} %" if m != "0" else "") + (", si au-dessus de 200 j" if t == "1" else "") + (f", mise selon nervosité ({v} %)" if v != "0" else "")


def voisins(c):
    f, a, b, m, t, v = c.split("-")
    o = []
    for k, x in ((1, a), (2, b)):
        if x != "0":
            for d in (.8, 1.25):
                y = [f, a, b, m, t, v]
                y[k] = str(max(3, round(int(x) * d)))
                o.append("-".join(y))
    return o


def lire(u):
    for essai in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(API + u, headers={"User-Agent": "Mozilla/5.0"}), timeout=30) as r:
                return json.load(r)
        except Exception:
            if essai == 2:
                raise
            time.sleep(4)


def charger():
    S, maintenant = {}, time.time() * 1000
    for c in CRYPTOS:
        t = 1502928000000
        while True:
            k = lire(f"klines?symbol={c}USDT&interval=1d&limit=1000&startTime={t}")
            S.setdefault(c, []).extend(k)
            if len(k) < 1000:
                break
            t = k[-1][0] + 86400000
    n = max(len(v) for v in S.values())
    O, H, B, F = (np.full((n, 3), np.nan) for _ in range(4))
    for j, c in enumerate(CRYPTOS):
        x = np.array([[float(y) for y in l[1:5]] for l in S[c]])
        O[-len(x):, j], H[-len(x):, j], B[-len(x):, j], F[-len(x):, j] = x.T
    jours = np.array([datetime.datetime.fromtimestamp(l[0] / 1000, datetime.timezone.utc).strftime("%Y-%m-%d") for l in S["BTC"]])
    return {"j": jours, "o": O, "h": H, "b": B, "c": F, "fini": S["BTC"][-1][6] < maintenant, "memo": {}}


def memo(D, cle, f):
    if cle not in D["memo"]:
        D["memo"][cle] = f()
    return D["memo"][cle]


def moyenne(D, n):
    def f():
        x, o = D["c"], np.full(D["c"].shape, np.nan)
        for j in range(3):
            d = int(np.isnan(x[:, j]).sum())
            s = np.cumsum(np.r_[0, x[d:, j]])
            o[d + n - 1:, j] = (s[n:] - s[:-n]) / n
        return o
    return memo(D, ("m", n), f)


def lissee(D, n):
    def f():
        x, o, k = D["c"], np.full(D["c"].shape, np.nan), 2 / (n + 1)
        for j in range(3):
            d = int(np.isnan(x[:, j]).sum())
            e = x[d, j]
            for i in range(d, len(x)):
                e += k * (x[i, j] - e)
                if i >= d + n:
                    o[i, j] = e
        return o
    return memo(D, ("l", n), f)


def extreme(D, n, haut):
    def f():
        x, o = D["h" if haut else "b"], np.full(D["c"].shape, np.nan)
        v = np.lib.stride_tricks.sliding_window_view(x, n, axis=0)
        o[n:] = (v.max(-1) if haut else v.min(-1))[:-1]
        return o
    return memo(D, ("x", n, haut), f)


def poids(D, code):
    """Part voulue par crypto à chaque clôture ; rien du futur n'est lu."""
    f, a, b, m, t, v = code.split("-")
    a, b, m, v, c = int(a), int(b), int(m) / 100, int(v), D["c"]
    with np.errstate(invalid="ignore"):
        if f in ("moyenne", "elan"):
            ref = moyenne(D, a) if f == "moyenne" else np.r_[np.full((a, 3), np.nan), c[:-a]]
            entre, sort = c > ref * (1 + m), c < ref * (1 - m)
        elif f == "croix":
            entre = moyenne(D, a) > moyenne(D, b); sort = ~entre
        elif f == "lisse":
            entre = lissee(D, a) > lissee(D, b); sort = ~entre
        elif f == "deux":
            entre = (c > moyenne(D, a)) & (c > moyenne(D, b)); sort = ~entre
        else:
            entre, sort = c > extreme(D, a, True), c < extreme(D, b, False)
        if t == "1":
            g = c > moyenne(D, 200)
            entre, sort = entre & g, sort | ~g
    e = np.where(entre, 1.0, np.where(sort, 0.0, np.nan))
    e[0] = 0
    i = np.where(np.isnan(e), 0, np.arange(len(e))[:, None])
    e = np.take_along_axis(e, np.maximum.accumulate(i, 0), 0)
    dispo = memo(D, "dispo", lambda: np.cumsum(~np.isnan(c), 0) >= 365)
    e = e * dispo / np.maximum(dispo.sum(1, keepdims=True), 1)
    if v:
        def nerf():
            r, o = np.diff(np.log(c), axis=0, prepend=np.nan), np.full(c.shape, np.nan)
            o[29:] = np.lib.stride_tricks.sliding_window_view(r, 30, axis=0).std(-1)
            return o * 365 ** .5
        e = e * np.nan_to_num(np.minimum(1, v / 100 / memo(D, "nerf", nerf)))
    return e


def rendements(D, W):
    """W[i], décidé à la clôture i, tenu de l'ouverture i+1 à l'ouverture i+2. Le résultat porte la date i+1."""
    o = D["o"]
    r = np.nan_to_num(o[2:] / o[1:-1] - 1)
    w = W[:-2]
    av = np.r_[np.zeros((1, 3)), w[:-1]]
    ordres = np.abs(w - av)
    ordres[ordres < .02] = 0  # on ne paie pas pour de la poussière
    return D["j"][1:-1], (w * r).sum(1) - ordres.sum(1) * FRAIS, ordres


def mesurer(r):
    if len(r) < 20:
        return dict(an=0, note=0, chute=0)
    e = np.cumprod(1 + r)
    s = r.std()
    return dict(an=round(100 * (float(e[-1]) ** (365 / len(r)) - 1), 1), note=round(float(r.mean() / s * 365 ** .5) if s else 0, 2), chute=round(100 * float((e / np.maximum.accumulate(np.r_[1, e])[1:]).min() - 1), 1))


def noter(D, code, a, b="9999"):
    j, r, _ = rendements(D, poids(D, code))
    return mesurer(r[(j >= a) & (j < b)])


def main():
    D, maintenant = charger(), datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="minutes")
    if not D["fini"]:  # le jour en cours ne sert que de dernière ouverture
        D["c"][-1] = D["c"][-2]
    T = json.load(open(FICHIER, encoding="utf-8")) if os.path.exists(FICHIER) else {
        "debut": maintenant, "championne": CHAMPIONNE, "banque": {}, "refuses": {}, "stages": {}, "journal": [], "passages": 0, "verifies": 0}
    dire = lambda t, k="info": T["journal"].append([maintenant, k, t])
    G = memo(D, "garder", lambda: np.where(np.cumsum(~np.isnan(D["c"]), 0) >= 365, 1.0, 0.0))
    G = G / np.maximum(G.sum(1, keepdims=True), 1)
    jg, rg, _ = rendements(D, G)
    garder = {k: mesurer(rg[(jg >= a) & (jg < b)]) for k, a, b in (("A", A0, B0), ("B", B0, FIN))}

    # 1 et 2 : inventer, noter sur la période de choix, ne jamais refaire
    tous = espace()
    reste = [c for c in tous if c not in T["banque"]]
    rng = random.Random(f"{maintenant[:13]}{T['passages']}")
    if T["championne"] not in T["banque"]:
        T["banque"][T["championne"]] = noter(D, T["championne"], A0, B0)["note"]
        reste.remove(T["championne"])
    elite = sorted(T["banque"], key=T["banque"].get, reverse=True)[:25]
    def ecart(c):  # ressemblance avec une bonne règle
        f, a, b, *x = c.split("-")
        return min((abs(math.log(int(a) / int(e[1]))) + abs(math.log((int(b) + 1) / (int(e[2]) + 1))) + sum(p != q for p, q in zip(x, e[3:])) * .3 if e[0] == f else 9) for e in (z.split("-") for z in elite))
    pres = sorted(rng.sample(reste, min(len(reste), 1500)), key=ecart)[:PAR_HEURE // 2]
    loin = [c for c in reste if c not in pres]
    neufs = pres + rng.sample(loin, min(len(loin), PAR_HEURE - len(pres)))
    for c in neufs:
        T["banque"][c] = noter(D, c, A0, B0)["note"]

    # 3 : vérifier seulement les 3 meilleures jamais vérifiées. Une bonne règle sans place attend son tour, elle n'est pas refusée.
    A = set(T.get("attente", [])) | {c for c, v in T["refuses"].items() if v == "plus de place en stage"}
    T["refuses"] = {c: v for c, v in T["refuses"].items() if c not in A}
    vues = set(T["refuses"]) | set(T["stages"]) | {T["championne"]} | A
    champ = {"A": noter(D, T["championne"], A0, B0), "B": noter(D, T["championne"], B0, FIN)}
    for c in [c for c in sorted(T["banque"], key=T["banque"].get, reverse=True) if c not in vues][:3]:
        T["verifies"] += 1
        a, b = noter(D, c, A0, B0), noter(D, c, B0, FIN)
        v = [(noter(D, x, A0, B0)["note"], noter(D, x, B0, FIN)["note"]) for x in voisins(c)]
        solide = sum(x > garder["A"]["note"] and y > garder["B"]["note"] for x, y in v)
        raison = ("ne bat pas « garder » depuis 2022" if b["note"] <= garder["B"]["note"] else "chute trop fort" if b["chute"] < garder["B"]["chute"] else
                  "ses réglages voisins ne tiennent pas" if solide < .75 * len(v) else "ne bat pas la championne depuis 2022" if b["note"] <= champ["B"]["note"] else "")
        if raison:
            T["refuses"][c] = raison
            dire(f"{nom(c)} : refusée, {T['refuses'][c]}.", "non")
        else:
            A.add(c)

    # 4 et 5 : juger les stages sur les jours jamais vus
    for c, s in list(T["stages"].items()):
        j, r, o = rendements(D, poids(D, c))
        g = j > s["depuis"]
        _, rc, _ = rendements(D, poids(D, T["championne"]))
        s |= {"jours": int(g.sum()), "ordres": int((o[g] > 0).sum()), "direct": round(100 * float(np.prod(1 + r[g]) - 1), 1), "direct_championne": round(100 * float(np.prod(1 + rc[g]) - 1), 1)}
        if s["jours"] >= JOURS_STAGE and s["ordres"] >= 5 or s["jours"] >= 2 * JOURS_STAGE:
            x, y = mesurer(r[g]), mesurer(rc[g])
            if s["direct"] > s["direct_championne"] and x["note"] > y["note"] and x["chute"] >= y["chute"]:
                dire(f"{nom(c)} remplace {nom(T['championne'])} : meilleure sur {s['jours']} jours jamais vus.", "champion")
                T["refuses"][T["championne"]] = "battue en direct"
                T["championne"] = c
                for z in T["stages"].values():
                    z["depuis"] = maintenant[:10]  # nouvelle championne, nouveaux duels
            else:
                T["refuses"][c] = "n'a pas battu la championne en direct"
                dire(f"{nom(c)} : stage raté.", "non")
            del T["stages"][c]
    for c in sorted(A, key=T["banque"].get, reverse=True)[:max(0, STAGES - len(T["stages"]))]:
        A.remove(c)
        T["stages"][c] = {"depuis": max(FIN, maintenant[:10]), "A": noter(D, c, A0, B0), "B": noter(D, c, B0, FIN), "jours": 0, "ordres": 0, "direct": 0.0, "direct_championne": 0.0}
        dire(f"{nom(c)} : a passé la vérification, commence son stage.", "oui")
    T["attente"] = sorted(A, key=T["banque"].get, reverse=True)
    T["passages"] += 1
    n, ans = len(T["banque"]), len(rg[(jg >= B0) & (jg < FIN)]) / 365
    champ = {"A": noter(D, T["championne"], A0, B0), "B": noter(D, T["championne"], B0, FIN)}
    W = poids(D, T["championne"])
    ref = {}
    for v in T["refuses"].values():
        ref[v] = ref.get(v, 0) + 1
    if neufs:
        dire(f"{len(neufs)} règles essayées, {n} dans la banque, {len(T['stages'])} en stage.")
    elif not any("toutes essayées" in x[2] for x in T["journal"]):
        dire(f"Les {n} règles sont toutes essayées. L'atelier suit maintenant les {len(T['stages'])} stagiaires, {len(A)} bonnes règles attendent leur tour.")
    T |= {"maj": maintenant, "cloture": str(D["j"][-1 if D["fini"] else -2]), "essais": n, "possibles": len(tous), "chance": round((2 * math.log(max(n, 2)) / ans) ** .5, 2), "garder": garder,
          "champion": {"nom": nom(T["championne"]), **champ, "poids": [round(100 * float(x)) for x in W[-1 if D["fini"] else -2]]},
          "noms": {c: nom(c) for c in T["stages"]}, "raisons": ref,
          "meilleures": [[nom(c), T["banque"][c], T["refuses"].get(c) or ("en stage" if c in T["stages"] else "championne" if c == T["championne"] else "pas encore vérifiée")] for c in sorted(T["banque"], key=T["banque"].get, reverse=True)[:8]],
          "journal": T["journal"][-60:]}
    with open(FICHIER, "w", encoding="utf-8") as f:
        json.dump(T, f, ensure_ascii=False, separators=(",", ":"))
    return T, D


if __name__ == "__main__":
    T, _ = main()
    print({k: T[k] for k in ("passages", "essais", "possibles", "verifies", "chance", "garder", "champion", "stages", "raisons")})
    for x in T["journal"][-5:]:
        print(x)
