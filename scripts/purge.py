"""Détecteur de purge : les positions à effet de levier fondent d'un coup (liquidations) pendant que le prix tombe.
Règle : en 24 heures, positions ouvertes −8 % ou pire ET prix −5 % ou pire. Le côté de la tendance (moyenne 200 jours) décide du reste.
Juge officiel : fichiers publics quotidiens de Binance (historique depuis 2020, un jour de retard).
Alerte rapide, chaque heure : OKX, qui réagit parfois autrement. Aucune bibliothèque à installer."""
import csv, datetime as dt, io, json, urllib.error, urllib.request, zipfile

OKX = "https://www.okx.com/api/v5/"
SEUIL_POS, SEUIL_PRIX = -8.0, -5.0


def lire(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=30) as r:
        return json.loads(r.read())["data"]


def fichier(chemin):
    url = "https://data.binance.vision/data/futures/um/daily/" + chemin
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=30) as r:
        z = zipfile.ZipFile(io.BytesIO(r.read()))
    return list(csv.reader(io.StringIO(z.read(z.namelist()[0]).decode())))


def binance(H):
    """Ajoute les jours manquants (heure par heure) et rend la liste [heure ISO, positions en BTC, prix]."""
    S = {x[0]: x[1:] for x in H.get("recent", [])}
    hier = dt.datetime.now(dt.timezone.utc).date() - dt.timedelta(days=1)
    for k in range(5, -1, -1):
        j = hier - dt.timedelta(days=k)
        if f"{j}T12:00:00+00:00" in S:
            continue
        try:
            bougies = {int(x[0]): float(x[4]) for x in fichier(f"klines/BTCUSDT/1h/BTCUSDT-1h-{j}.zip") if x[0].isdigit()}
            mesures = {x[0][:16]: float(x[2]) for x in fichier(f"metrics/BTCUSDT/BTCUSDT-metrics-{j}.zip")[1:]}
        except urllib.error.HTTPError:
            continue
        for ms, p in bougies.items():
            fin = dt.datetime.fromtimestamp(ms / 1000, dt.timezone.utc) + dt.timedelta(hours=1)
            for recul in (0, 5, 10, 15):
                o = mesures.get((fin - dt.timedelta(minutes=recul)).strftime("%Y-%m-%d %H:%M"))
                if o:
                    S[fin.isoformat()] = [round(o), round(p)]
                    break
    H["recent"] = [[k, *S[k]] for k in sorted(S)][-24 * 8:]
    return H["recent"]


def main():
    pos = {int(x[0]): float(x[2]) for x in lire(OKX + "rubik/stat/contracts/open-interest-history?instId=BTC-USDT-SWAP&period=1H&limit=100")}
    prix = {int(x[0]): float(x[4]) for x in lire(OKX + "market/candles?instId=BTC-USDT&bar=1H&limit=300")}
    jours = [float(x[4]) for x in lire(OKX + "market/candles?instId=BTC-USDT&bar=1Dutc&limit=201")][1:]
    moy, h = sum(jours) / len(jours), 3600_000
    serie = []
    for t in sorted(pos):  # position au temps t = prix d'ouverture de l'heure = clôture de l'heure d'avant
        if t - 24 * h in pos and t - h in prix and t - 25 * h in prix:
            serie.append([t, round(100 * (pos[t] / pos[t - 24 * h] - 1), 1), round(100 * (prix[t - h] / prix[t - 25 * h] - 1), 1), round(prix[t - h])])
    with open("data/purge_histo.json", encoding="utf-8") as f:
        H = json.load(f)
    heure = lambda t: dt.datetime.fromtimestamp(t / 1000, dt.timezone.utc)
    iso = dt.datetime.fromisoformat
    try:
        R = binance(H)
    except Exception as e:
        print("binance:", e)
        R = H.get("recent", [])
    D = {x[0]: x[1:] for x in R}
    officiel = None
    for k, o, p in R:
        avant = D.get((iso(k) - dt.timedelta(hours=24)).isoformat())
        if not avant:
            continue
        a, b = 100 * (o / avant[0] - 1), 100 * (p / avant[1] - 1)
        officiel = {"heure": k, "pos24": round(a, 1), "prix24": round(b, 1), "positions": o}
        if a <= SEUIL_POS and b <= SEUIL_PRIX and all((iso(k) - iso(x["t"])).total_seconds() >= 7 * 86400 for x in H["cas"]):
            H["cas"].append({"t": k, "prix": p, "pos": round(a), "chute": round(b), "hausse": p > moy, "j3": None})
    for x in H["cas"]:
        fin = D.get((iso(x["t"]) + dt.timedelta(days=3)).isoformat())
        if x["j3"] is None and fin:
            x["j3"] = round(100 * (fin[1] / x["prix"] - 1), 1)
    with open("data/purge_histo.json", "w", encoding="utf-8") as f:
        json.dump(H, f, ensure_ascii=False, separators=(",", ":"))
    t, a, b, p = serie[-1]
    recent = [x for x in H["cas"] if (heure(t) - iso(x["t"])).total_seconds() < 4 * 86400]
    alerte = [x for x in serie[-24:] if x[1] <= SEUIL_POS and x[2] <= SEUIL_PRIX]
    out = {"heure": heure(t).isoformat(), "prix": p, "pos24": a, "prix24": b, "moy200": round(moy), "hausse": p > moy, "officiel": officiel,
           "purge": recent[-1] if recent else None, "alerte": heure(alerte[-1][0]).isoformat() if alerte else None}
    with open("data/purge.json", "w", encoding="utf-8") as f:
        json.dump(out, f, separators=(",", ":"))
    print(json.dumps(out))


if __name__ == "__main__":
    main()
