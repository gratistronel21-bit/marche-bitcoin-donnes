"""L'équipe de la boucle d'entraînement : un petit réseau de neurones, un « robot » (une fonction) par étape.

Question posée : le Bitcoin sera-t-il plus haut dans 90 jours ? Chaque semestre depuis 2016, l'équipe apprend sur le passé
seulement (écart de 90 jours), puis prédit le semestre suivant sans y toucher. Le gardien compare avec de faux historiques.
Réglages fixés avant de voir les résultats ; les changer après coup serait tricher.
"""
import datetime, json, sys
from multiprocessing import Pool
import numpy as np
import pandas as pd
import moteur

H, NEURONES, PAS, VITESSE, FREIN, GRAINES, FAUX = 90, 8, 300, 0.5, 0.01, 3, 200


def predicteur(w, X):
    cache = np.tanh(X @ w[0] + w[1])
    return 1 / (1 + np.exp(-(cache @ w[2] + w[3]))), cache


def correcteur(p, y):          # l'erreur : ce qu'on a dit moins ce qui est arrivé
    return p - y


def compteur_de_perte(p, y, w):  # à quel point l'erreur est mauvaise
    p = np.clip(p, 1e-9, 1 - 1e-9)
    return -np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)) + FREIN / 2 * ((w[0] ** 2).sum() + (w[2] ** 2).sum())


def retropropagateur(w, X, erreur, cache):  # le gradient : la part de chaque poids dans la perte
    e = erreur / len(X)
    derriere = np.outer(e, w[2]) * (1 - cache ** 2)
    return [X.T @ derriere + FREIN * w[0], derriere.sum(0), cache.T @ e + FREIN * w[2], e.sum()]


def descendeur(w, g):          # la descente de gradient : chaque poids recule un peu
    return [a - VITESSE * b for a, b in zip(w, g)]


def depart(n, graine):
    rng = np.random.default_rng(graine)
    return [rng.normal(0, 1 / np.sqrt(n), (n, NEURONES)), np.zeros(NEURONES), rng.normal(0, 1 / np.sqrt(NEURONES), NEURONES), 0.0]


def entraineur(X, y, graine):  # la boucle
    w, pertes = depart(X.shape[1], graine), []
    for i in range(PAS):
        p, cache = predicteur(w, X)
        if i in (0, PAS - 1):
            pertes.append(compteur_de_perte(p, y, w))
        w = descendeur(w, retropropagateur(w, X, correcteur(p, y), cache))
    return w, pertes


def verificateur():
    """Gardien du calcul : la rétropropagation doit donner le même gradient qu'un petit essai poids par poids."""
    rng = np.random.default_rng(1)
    X, y, w = rng.normal(size=(50, 6)), rng.integers(0, 2, 50).astype(float), depart(6, 2)
    p, cache = predicteur(w, X)
    g = retropropagateur(w, X, correcteur(p, y), cache)
    for k, i in ((0, (2, 3)), (1, (1,)), (2, (4,))):
        pertes = []
        for d in (1e-5, -1e-5):
            v = [np.array(a, copy=True) for a in w]
            v[k][i] += d
            pertes.append(compteur_de_perte(predicteur(v, X)[0], y, v))
        assert abs((pertes[0] - pertes[1]) / 2e-5 - g[k][i]) < 1e-6, "la rétropropagation est fausse"


def marcheur(F, futur):
    """Apprend sur le passé, prédit le semestre suivant, recommence."""
    S, pertes = pd.Series(np.nan, F.index), []
    for t in pd.date_range("2016-01-01", F.index[-1], freq="6MS"):
        passe = (F.index < t - pd.Timedelta(days=H + 1)) & futur.notna().values
        cur = (F.index >= t) & (F.index < t + pd.DateOffset(months=6))
        moy, ecart = F[passe].mean(), F[passe].std().replace(0, 1)
        Z = ((F - moy) / ecart).clip(-5, 5).fillna(0).values
        y = (futur.values[passe] > 0).astype(float)
        sorties = []
        for graine in range(GRAINES):
            w, avant_apres = entraineur(Z[passe], y, graine)
            sorties.append(predicteur(w, Z[cur])[0])
            pertes.append(avant_apres)
        S[cur] = np.mean(sorties, axis=0)
    return S, np.mean(pertes, axis=0)


def note(S, futur, jours):
    return float(moteur.auc(S[jours].values, (futur[jours] > 0).values))


def faux_essai(a):
    F, futur, k, jours_moteur = a
    v = futur.dropna()
    faux = pd.Series(np.roll(v.values, k), v.index).reindex(futur.index)
    return note(marcheur(F, faux)[0], faux, jours_moteur)


def main():
    verificateur()
    D = pd.read_pickle(sys.argv[1]) if len(sys.argv) > 1 else moteur.charger()
    F = moteur.indicateurs(D)
    futur = np.log(D.PriceUSD).shift(-H) - np.log(D.PriceUSD)
    M = moteur.voter(F, futur, H)[0]
    S, pertes = marcheur(F, futur)
    jours = M.notna() & S.notna() & futur.notna()  # mêmes jours pour l'équipe et le moteur
    vrai = note(S, futur, jours)
    n = int(futur.notna().sum())
    with Pool() as pool:
        faux = np.array(pool.map(faux_essai, [(F, futur, int(k), jours) for k in np.linspace(365, n - 365, FAUX).astype(int)]))
    r = {"auc": round(vrai, 3), "auc_moteur": round(note(M, futur, jours), 3),
         "auc_moitie_moitie": round(note((S.rank(pct=True) + (M + 1) / 2) / 2, futur, jours), 3),
         "faux_median": round(float(np.median(faux)), 3), "faux_95": round(float(np.percentile(faux, 95)), 3),
         "faux_max": round(float(faux.max()), 3), "p": round(float((1 + (faux >= vrai).sum()) / (1 + len(faux))), 3),
         "perte_avant": round(float(pertes[0]), 3), "perte_apres": round(float(pertes[1]), 3),
         "aujourdhui": round(float(S.dropna().iloc[-1]), 2), "date": str(S.dropna().index[-1].date()),
         "jours": int(jours.sum()), "faux": FAUX,
         "maj": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="minutes")}
    for nom, a, b in (("2016-2020", "2016", "2020"), ("2021-2026", "2021", "2026")):
        j = jours & (F.index >= a) & (F.index <= b + "-12-31")
        r[nom] = {"equipe": round(note(S, futur, j), 3), "moteur": round(note(M, futur, j), 3)}
    with open("data/equipe.json", "w", encoding="utf-8") as f:
        json.dump(r, f, ensure_ascii=False, indent=1)
    print(json.dumps(r, ensure_ascii=False))


if __name__ == "__main__":
    main()
