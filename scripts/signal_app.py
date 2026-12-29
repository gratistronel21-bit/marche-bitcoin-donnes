"""Signaux de l'app, chaque heure. Deux forces :
FORT   : purge dans une tendance en hausse, ou feu à deux clés qui s'allume.
REPÈRE : la journée a fini au plus bas ou au plus haut de 30 jours. Un repère montre l'endroit, il ne prédit pas la suite."""
import datetime as dt, json, urllib.request

COINBASE = "https://api.exchange.coinbase.com/products/BTC-USD/"
OKX = "https://www.okx.com/api/v5/market/"
UTC = dt.timezone.utc


def lire(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=30) as r:
        return json.loads(r.read())


def cours():
    """Fin de chaque journée UTC, puis le prix du moment. Vrais dollars (Coinbase) ; OKX en USDT seulement en secours."""
    auj = dt.datetime.combine(dt.datetime.now(UTC).date(), dt.time(), UTC)
    try:
        jours = {}
        for a in (598, 299):
            d, f = auj - dt.timedelta(days=a), auj - dt.timedelta(days=a - 298)
            for x in lire(f"{COINBASE}candles?granularity=86400&start={d:%Y-%m-%dT%H:%M:%SZ}&end={f:%Y-%m-%dT%H:%M:%SZ}"):
                jours[int(x[0]) * 1000] = float(x[4])
        jours[int(auj.timestamp() * 1000)] = float(lire(COINBASE + "ticker")["price"])
        t = sorted(jours)
        if len(t) < 400 or any(b - a != 86400_000 for a, b in zip(t, t[1:])):
            raise ValueError(f"journées manquantes ({len(t)})")
        return jours, "Coinbase (USD)"
    except Exception as e:
        print("coinbase:", e)
    L = lire(OKX + "candles?instId=BTC-USDT&bar=1Dutc&limit=300")["data"]
    L += lire(OKX + f"history-candles?instId=BTC-USDT&bar=1Dutc&limit=100&after={L[-1][0]}")["data"]
    return {int(x[0]): float(x[4]) for x in L}, "OKX (USDT)"


def ouvrir(nom, sinon):
    try:
        with open(f"data/{nom}.json", encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, ValueError):
        return sinon


def nb(x):
    return f"{round(x):,}".replace(",", " ")


def place(prix, serie):
    bas, haut = min(serie + [prix]), max(serie + [prix])
    return {"bas": round(bas), "haut": round(haut), "place": round(100 * (prix - bas) / (haut - bas)) if haut > bas else 50}


def main():
    jours, source = cours()
    t = sorted(jours)
    aujourd, prix = t[-1], jours[t[-1]]
    finis = [jours[k] for k in t[:-1]]
    date_fin = dt.datetime.fromtimestamp(t[-2] / 1000, UTC).date().isoformat()
    moy = sum(finis[-200:]) / len(finis[-200:])
    hausse = prix > moy
    S = ouvrir("signaux", {"envois": []})
    purge, moteur = ouvrir("purge", {}), ouvrir("moteur", {})
    E, maintenant = S["envois"], dt.datetime.now(UTC)
    nouveaux = []

    def ajouter(cle, sens, force, titre, texte, prix_signal, attente):
        for e in E:
            if e["type"] == cle and (maintenant - dt.datetime.fromisoformat(e["t"])).days < attente:
                return
        E.append({"id": f"{cle}-{maintenant:%Y%m%d%H}", "type": cle, "sens": sens, "force": force, "t": maintenant.isoformat(timespec="seconds"),
                  "titre": titre, "texte": texte, "prix": round(prix_signal), "j7": None, "j30": None})
        nouveaux.append(titre)

    pg = purge.get("purge")
    if pg and pg["hausse"]:
        ajouter("purge", "achat", "fort", f"Signal fort d'achat : purge à {nb(pg['prix'])} $",
                "Beaucoup de traders viennent de se faire liquider, et la grande tendance monte. Depuis 2020 : plus haut trois jours après dans 81 % des cas (21 cas).", pg["prix"], 7)
    cles = moteur.get("cles") or {}
    allume = cles.get("fois", [])
    if allume and (maintenant.date() - dt.date.fromisoformat(allume[-1]["date"])).days <= 3:
        ajouter("cles", "achat", "fort", f"Signal fort d'achat : les deux clés, à {nb(prix)} $",
                "La peur a vidé le marché et l'argent revient. Depuis 2011 : plus haut un an après, cinq fois sur cinq. Pas prouvé : le hasard fait souvent aussi bien.", prix, 180)
    if cles.get("a_perte"):
        ajouter("perte", "achat", "bon", f"Zone à satoshis : Bitcoin à {nb(prix)} $",
                f"Le détenteur moyen est à perte (coût moyen {nb(cles['cout'])} $). Acheter seulement dans ces moments a donné 28 % plus de sats qu'acheter chaque semaine depuis 2018, mais 20 % de moins de 2014 à 2017.", prix, 30)
    fin, avant = finis[-1], finis[-30:-1]
    stats, tend = moteur.get("signaux") or {}, "hausse" if fin > moy else "baisse"
    for cle, vrai, mot in (("bas", fin <= min(avant), "bas"), ("haut", fin >= max(avant), "haut")):
        r = stats.get(f"{cle}_{tend}")
        if vrai and r:
            ajouter(cle, "achat" if cle == "bas" else "vente", "repère", f"Repère : plus {mot} du mois, {nb(fin)} $",
                    f"La journée a fini au plus {mot} des 30 derniers jours. Dans une tendance en {tend}, le prix était plus haut sept jours après {r['j7'][0]} fois sur 100 (habitude : {r['j7'][1]}).", fin, 14)
    for e in E:
        t0 = dt.datetime.fromisoformat(e["t"])
        for h in (7, 30):
            if e[f"j{h}"] is None and maintenant >= t0 + dt.timedelta(days=h):
                k = int(dt.datetime.combine((t0 + dt.timedelta(days=h)).date(), dt.time(), UTC).timestamp() * 1000)
                if k in jours:
                    e[f"j{h}"] = round(100 * (jours[k] / e["prix"] - 1), 1)
    fort = [e for e in E if e["force"] == "fort" and (maintenant - dt.datetime.fromisoformat(e["t"])).total_seconds() < 3 * 86400]
    out = {"heure": maintenant.isoformat(timespec="seconds"), "prix": round(prix), "source": source, "hausse": hausse, "moy200": round(moy), "journee": date_fin,
           "semaine": place(prix, finis[-7:]), "mois": place(prix, finis[-30:]), "annee": place(prix, finis[-365:]),
           "etat": "fort" if fort else "bas" if prix <= min(finis[-30:]) else "haut" if prix >= max(finis[-30:]) else "perte" if cles.get("a_perte") else "rien",
           "purge": bool(pg), "cle1": cles.get("cle1"), "cle2": cles.get("cle2"), "p90": (moteur.get("horizons", {}).get("90", {}) or {}).get("p"), "sats50": round(50e8 / prix), "sats50_an": round(sum(50e8 / x for x in finis[-365:]) / len(finis[-365:])), "a_perte": cles.get("a_perte"), "cout": cles.get("cout"), "envois": E[-60:]}
    with open("data/signaux.json", "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    print(len(finis), "jours |", json.dumps(out, ensure_ascii=False)[:600], "| nouveaux :", nouveaux)


if __name__ == "__main__":
    main()
