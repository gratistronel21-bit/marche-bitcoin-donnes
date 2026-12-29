"""Terminal de Caroville : trois comptes en FAUX ARGENT, actualisés chaque heure. Aucun ordre réel, aucune clé.

Décision une fois par jour, à la clôture UTC, sur BTC, ETH et SOL ; 0,4 % de frais par ordre ; un tiers du compte par crypto.
  championne: suit la règle championne de l'atelier (data/atelier.json), au départ la moyenne de 50 jours ;
  elan      : entre si z > 1 et RSI > 55, sort si z < 0 (z = écart à la moyenne lissée de 20 jours) ;
  garder    : achète les trois au départ et ne touche plus à rien (le repère à battre)."""
import datetime, json, os, statistics, time, urllib.request

API, CRYPTOS, FRAIS, DEPART = "https://data-api.binance.vision/api/v3/", ("BTC", "ETH", "SOL"), .004, 50.0
FICHIER = "data/terminal.json"


def lire(u):
    for essai in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(API + u, headers={"User-Agent": "Mozilla/5.0"}), timeout=30) as r:
                return json.load(r)
        except Exception:
            if essai == 2:
                raise
            time.sleep(4)


def mesures(c):
    """Clôtures finies, de la plus vieille à la plus récente."""
    e, h, b = c[0], 0.0, 0.0
    for a, x in zip(c, c[1:]):
        e += (x - e) * 2 / 21
        h += (max(x - a, 0) - h) / 14
        b += (max(a - x, 0) - b) / 14
    return {"m50": sum(c[-50:]) / 50, "z": (c[-1] - e) / statistics.stdev(c[-20:]), "rsi": 100 - 100 / (1 + h / b) if b else 100.0}


def veut(regle, m, dedans, cible):
    if regle == "garder":
        return True
    if regle == "championne":
        return cible > 0
    return m["z"] >= 0 if dedans else m["z"] > 1 and m["rsi"] > 55


def main():
    maintenant = datetime.datetime.now(datetime.timezone.utc)
    T = json.load(open(FICHIER, encoding="utf-8")) if os.path.exists(FICHIER) else {
        "debut": maintenant.isoformat(timespec="minutes"), "comptes": {r: {"argent": DEPART, "pos": {}, "trades": [], "vu": ""} for r in ("championne", "elan", "garder")}, "courbe": []}
    prix, M, jour = {}, {}, ""
    A = json.load(open("data/atelier.json", encoding="utf-8"))
    cible = dict(zip(CRYPTOS, A["champion"]["poids"]))  # en % du compte
    for c in CRYPTOS:
        k = lire(f"klines?symbol={c}USDT&interval=1d&limit=400")
        fini = [x for x in k if x[6] < maintenant.timestamp() * 1000]
        cl = [float(x[4]) for x in fini]
        prix[c], M[c] = float(k[-1][4]), {**mesures(cl), "cloture": cl[-1]}
        jour = datetime.datetime.fromtimestamp(fini[-1][0] / 1000, datetime.timezone.utc).date().isoformat()
    val = lambda q: q["argent"] + sum(p["q"] * prix[c] for c, p in q["pos"].items())
    for r, q in T["comptes"].items():
        # une seule décision par clôture, et la championne attend que l'atelier ait lu cette clôture
        if q["vu"] != jour and (r != "championne" or A["cloture"] == jour):
            for c in CRYPTOS:
                dedans = c in q["pos"]
                v = veut(r, M[c], dedans, cible[c])
                if v and not dedans:
                    mise = min(q["argent"], val(q) * (cible[c] / 100 if r == "championne" else 1 / 3))
                    q["pos"][c] = {"q": mise * (1 - FRAIS) / prix[c], "prix": prix[c], "t": maintenant.isoformat(timespec="minutes")}
                    q["argent"] -= mise
                    q["trades"].append({"t": maintenant.isoformat(timespec="minutes"), "c": c, "sens": "achat", "prix": prix[c]})
                elif dedans and not v:
                    p = q["pos"].pop(c)
                    q["argent"] += p["q"] * prix[c] * (1 - FRAIS)
                    q["trades"].append({"t": maintenant.isoformat(timespec="minutes"), "c": c, "sens": "vente", "prix": prix[c], "gain": round(100 * (prix[c] / p["prix"] * (1 - FRAIS) ** 2 - 1), 1)})
            q["vu"] = jour
            q["trades"] = q["trades"][-200:]
        q["valeur"] = round(val(q), 2)
    T["courbe"] = (T["courbe"] + [[int(maintenant.timestamp()), *[q["valeur"] for q in T["comptes"].values()]]])[-3000:]
    T |= {"maj": maintenant.isoformat(timespec="seconds"), "cloture": jour, "prix": prix, "regle": A["champion"]["nom"], "mesures": {c: {k: round(v, 4) for k, v in m.items()} for c, m in M.items()}}
    with open(FICHIER, "w", encoding="utf-8") as f:
        json.dump(T, f, ensure_ascii=False, separators=(",", ":"))
    print(T["maj"], jour, {r: q["valeur"] for r, q in T["comptes"].items()}, {r: list(q["pos"]) for r, q in T["comptes"].items()})


if __name__ == "__main__":
    main()
