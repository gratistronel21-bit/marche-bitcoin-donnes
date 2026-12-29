"""L'épreuve du faux graphique : un « générateur » fabrique de faux Bitcoins, la salle et l'équipe les tradent.

Deux sortes de faux : « dés » (les vraies variations de chaque jour, mélangées) et « blocs » (mélangées par tranches
de 90 jours, ce qui garde les élans et les tempêtes du passé). Seules les règles qui ne lisent que le prix sont jouées.
"""
import json, sys
from multiprocessing import Pool
import numpy as np
import pandas as pd
import equipe, moteur, salle

N_SALLE, N_EQUIPE = 500, 60
AUTRES = ("Coût des détenteurs", "Peur", "VIX")  # règles qui lisent autre chose que le prix


def generateur(p, bloc, graine):
    rng = np.random.default_rng(graine)
    r = np.log(p).diff().dropna().values
    k = rng.integers(0, len(r) - bloc + 1, len(r) // bloc + 1)
    melange = rng.permutation(r) if bloc == 1 else np.concatenate([r[i:i + bloc] for i in k])[:len(r)]
    return pd.Series(p.iloc[0] * np.exp(np.r_[0, melange.cumsum()]), p.index)


def jouer_salle(D):
    T, p = salle.traders(D)
    T = T[[c for c in T if not c.startswith(AUTRES)]]
    r = p.pct_change()[salle.DEBUT:]
    pos = T.shift(1).fillna(0)[salle.DEBUT:]
    net = pos.mul(r, axis=0) - salle.FRAIS * pos.diff().abs().fillna(pos.iloc[:1])
    notes = net.mean() / net.std().replace(0, np.inf) * np.sqrt(365)
    garder = r.mean() / r.std() * np.sqrt(365)
    return float(notes.max()), float((notes > garder).mean()), notes


def jouer_equipe(p):
    lp = np.log(p)
    rap = lambda a, b: np.log(p.rolling(a).mean() / p.rolling(b).mean())
    F = pd.DataFrame({"tendance": np.log(p / p.rolling(200).mean()), "croix": rap(50, 200), "e30": lp.diff(30),
                      "e90": lp.diff(90), "e365": lp.diff(365)}).shift(1)
    futur = lp.shift(-equipe.H) - lp
    S = equipe.marcheur(F, futur)[0]
    return equipe.note(S, futur, S.notna() & futur.notna())


def essai(a):
    D, bloc, graine, avec_equipe = a
    E = D[["PriceUSD", "CapMVRVCur", "fng", "vix"]].copy()
    if bloc:
        E["PriceUSD"] = generateur(D.PriceUSD, bloc, graine)
    meilleur, part, _ = jouer_salle(E)
    return meilleur, part, jouer_equipe(E.PriceUSD) if avec_equipe else None


def main():
    D = pd.read_pickle(sys.argv[1]) if len(sys.argv) > 1 else moteur.charger()
    D = D[D.PriceUSD.notna()]
    meilleur, part, notes = jouer_salle(D)
    vrai_equipe = jouer_equipe(D.PriceUSD)
    r = {"vrai": {"meilleur_trader": notes.idxmax(), "note": round(meilleur, 2), "battent_garder": round(100 * part),
                  "equipe_auc": round(vrai_equipe, 3)}, "traders": len(notes), "graphiques_salle": N_SALLE,
         "graphiques_equipe": N_EQUIPE, "date": str(D.index[-1].date())}
    with Pool() as pool:
        for nom, bloc in (("des", 1), ("blocs", 90)):
            x = pool.map(essai, [(D, bloc, g, g < N_EQUIPE) for g in range(N_SALLE)], chunksize=1)
            m, e = np.array([v[0] for v in x]), np.array([v[2] for v in x if v[2] is not None])
            r[nom] = {"note_typique": round(float(np.median(m)), 2), "note_95": round(float(np.percentile(m, 95)), 2),
                      "faux_font_aussi_bien": round(100 * float((m >= meilleur).mean())),
                      "battent_garder": round(100 * float(np.mean([v[1] for v in x]))),
                      "equipe_typique": round(float(np.median(e)), 3), "equipe_95": round(float(np.percentile(e, 95)), 3),
                      "equipe_aussi_bien": round(100 * float((e >= vrai_equipe).mean()))}
    with open("data/graphiques.json", "w", encoding="utf-8") as f:
        json.dump(r, f, ensure_ascii=False, indent=1)
    print(json.dumps(r, ensure_ascii=False))


if __name__ == "__main__":
    main()
