"""Qui achète la peur, qui achète l'euphorie : détenteurs patients, clients des fonds BlackRock, sociétés et États.
Montants publics et agrégés seulement. Tourne une fois par nuit; si une source est absente, l'ancien chiffre reste."""
import datetime as dt, html, json, re, time, urllib.request

import numpy as np
import pandas as pd

UA = {"User-Agent": "Mozilla/5.0 (marche-bitcoin-donnes)"}
BASE = "data/gros_base.json"
QUI = {"strategy": "Strategy", "trump-media-technology-group-corp": "Trump Media", "tesla": "Tesla", "metaplanet": "Metaplanet",
       "xxi": "Twenty One", "block": "Block", "mara-holdings": "MARA (mineur)", "bhutan": "Bhoutan (mineur)", "germany": "Allemagne (saisie)"}


def lire(url):
    for essai in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=40) as r:
                return r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code != 429 or essai == 3:
                raise
            time.sleep(20)


def fonds(annee, mois):
    """Entrées et sorties quotidiennes (M$) : fonds IBIT de BlackRock, puis total des fonds américains."""
    nom = dt.date(annee, mois, 1).strftime("%B").lower()
    page, out = lire(f"https://www.tftc.io/bitcoin-etf-flows/{nom}-{annee}"), {}
    n = lambda x: None if x in ("–", "-", "") else (-1 if "(" in x else 1) * float(re.sub(r"[(),$]", "", x))
    for table in re.findall(r"<table.*?</table>", page, re.S):
        L = [[html.unescape(re.sub(r"<[^>]+>", "", c)).strip() for c in re.findall(r"<t[hd].*?</t[hd]>", l, re.S)] for l in re.findall(r"<tr.*?</tr>", table, re.S)]
        if not L or "IBIT" not in L[0] or "Date" not in L[0][0]:
            continue
        for l in L[1:]:
            try:
                out[str(dt.datetime.strptime(l[0], "%b %d, %Y").date())] = [n(l[L[0].index("IBIT")]), n(l[-1])]
            except ValueError:
                continue
    return out


def recueillir():
    try:
        with open(BASE, encoding="utf-8") as f:
            B = json.load(f)
    except FileNotFoundError:
        B = {"fonds": {}, "patients": {}, "gros": {}}
    err = []
    jour = dt.date.today()
    mois = [(a, m) for a in range(2024, jour.year + 1) for m in range(1, 13) if (a, m) <= (jour.year, jour.month)]
    for a, m in (mois if not B["fonds"] else mois[-2:]):
        try:
            B["fonds"].update(fonds(a, m))
        except Exception as e:
            err.append(f"fonds {a}-{m}: {e}"[:150])
    try:
        for x in json.loads(lire("https://bitcoin-data.com/v1/long-term-hodler-supply-btc")):
            if x.get("longTermHodlerSupplyBtc"):
                B["patients"][x["d"]] = round(float(x["longTermHodlerSupplyBtc"]))
    except Exception as e:
        err.append(f"patients: {e}"[:150])
    for cle in QUI:
        try:
            T = json.loads(lire(f"https://api.coingecko.com/api/v3/public_treasury/{cle}/transaction_history?per_page=250"))["transactions"]
            B["gros"][cle] = sorted([str(dt.datetime.fromtimestamp(x["date"] / 1000, dt.timezone.utc).date()), x["holding_net_change"], x["average_entry_value_usd"] or 0, x["holding_balance"]]
                                    for x in T if x["coin_id"] == "bitcoin")
        except Exception as e:
            err.append(f"{cle}: {e}"[:150])
        time.sleep(4)
    with open(BASE, "w", encoding="utf-8") as f:
        json.dump(B, f, separators=(",", ":"))
    return B, err


def main():
    from moteur import charger
    D = charger()
    p, F = D.PriceUSD.ffill(), D.fng.ffill()
    B, err = recueillir()
    L = pd.Series({pd.Timestamp(k): v for k, v in B["patients"].items()}).sort_index().astype(float)
    E = pd.DataFrame(B["fonds"], index=["ibit", "tot"]).T.astype(float)
    E.index = pd.to_datetime(E.index)
    E = E.sort_index()
    fe = F.reindex(E.index)
    T = pd.DataFrame({"prix": p.resample("QE").mean(), "peur": F.resample("QE").mean()})
    T["patients"] = L.resample("QE").last().diff() / 1000
    T["fonds"] = E.ibit.resample("QE").sum() / 1000
    T.loc[T.index < "2024-01-01", "fonds"] = np.nan
    T = T["2023-01-01":]
    v = L.diff(30).shift(1)
    essai = {}
    for h in (30, 90, 180):
        x = pd.DataFrame({"v": v, "f": (p.shift(-h) / p - 1).reindex(L.index)}).dropna()
        h1 = lambda m: round(100 * float((x.f[m] > 0).mean()))
        essai[str(h)] = [h1(x.v > 0), h1(x.v <= 0), h1(x.v == x.v)]
    gros, now = [], float(p.iloc[-1])
    for cle, nom in QUI.items():
        t = pd.DataFrame(B["gros"].get(cle, []), columns=["d", "n", "prix", "solde"])
        if t.empty:
            continue
        t["d"] = pd.to_datetime(t.d)
        t["m"] = t.d.map(lambda d: float(p.asof(d)))
        if cle in ("tesla", "block"):  # déclarent une fois par trimestre : prix moyen des 90 jours d'avant
            t["m"] = t.d.map(lambda d: float(p[d - pd.Timedelta(days=90):d].mean()))
        t["prix"] = t.prix.where((t.prix > 0.6 * t.m) & (t.prix < 1.6 * t.m), t.m)
        t["peur"] = t.d.map(lambda d: float(F.asof(d)))
        a, s = t[t.n > 0], t[t.n < 0]
        ligne = {"nom": nom, "achete": round(float(a.n.sum())), "solde": round(float(t.solde.iloc[-1])), "prix": round(float((a.n * a.prix).sum() / a.n.sum())),
                 "peur": round(100 * float(a.n[a.peur <= 25].sum() / a.n.sum())), "vendu": round(-float(s.n.sum())),
                 "prix_vente": round(float((s.n * s.m).sum() / s.n.sum())) if len(s) else None, "derniere": str(t.d.iloc[-1].date())}
        ligne["gain"] = round(100 * (now / ligne["prix"] - 1))
        gros.append(ligne)
    out = {"date": str(p.index[-1].date()), "prix": round(now), "trimestres": [
        {"t": f"{i.year} T{i.quarter}", "prix": round(r.prix), "peur": round(r.peur), "patients": None if pd.isna(r.patients) else round(r.patients), "fonds": None if pd.isna(r.fonds) else round(r.fonds, 1)} for i, r in T.iterrows()],
        "fonds_jour": {"peur": round(float(E.ibit[fe <= 25].mean())), "euphorie": round(float(E.ibit[fe >= 75].mean())), "jours": [int((fe <= 25).sum()), int((fe >= 75).sum())]},
        "patients_essai": essai, "patients_depuis": str(L.index[0].date()), "gros": gros, "erreurs": err}
    with open("data/gros.json", "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    print(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    main()
