#!/usr/bin/env python3
"""Bot 3 « Tendance » (FAUX ARGENT, aucun ordre réel). Règle figée le 29 déc. 2026, ne pas la retoucher avant 30 trades fermés.
Achat seulement, bougies 4 h (Kraken, public) : clôture au-dessus du plus haut des 100 bougies d'avant, entrée à l'ouverture suivante,
stop à 3 ATR qui suit la meilleure clôture, sans cible. Mise : un stop touché coûte environ 1 % du capital, jamais plus d'un tiers par crypto.
Rien n'est rejoué dans le passé : le journal ne contient que des trades pris après DEBUT."""
import csv, json, os, time
from bot_fvg import HERE, PAIRS, FEE, bougies, iso
DEBUT = 1798502400  # 2026-12-29 00:00 UTC
N, K, RISQUE, MAX = 100, 3, .01, 1 / 3
ETAT, JOURNAL = (os.path.join(HERE, f) for f in ('tendance_etat.json', 'tendance_journal.csv'))
COLS = ['coin', 'entree_utc', 'entree', 'stop_depart', 'sortie_utc', 'sortie', 'mise', 'gain', 'resultat_r', 'capital']

def atr(d, i):
    return sum(max(d[j][2] - d[j][3], abs(d[j][2] - d[j-1][4]), abs(d[j][3] - d[j-1][4])) for j in range(i - 13, i + 1)) / 14

def avancer(coin, d, s, fermes):
    """Traite les bougies fermées pas encore vues. s = état commun, modifié sur place."""
    vu = s['vu'].get(coin, DEBUT - 1)
    if vu >= DEBUT and d[0][0] > vu + 14400:
        raise RuntimeError(f'{coin} : bougies manquantes depuis {iso(vu)}')
    for i in range(N, len(d)):
        t, o, h, l, c = d[i]
        if t <= vu: continue
        pos, att = s['ouvert'].get(coin), s['attente'].pop(coin, None)
        if att and not pos:
            k = K * att
            mise = min(s['capital'] * RISQUE * o / k, s['capital'] * MAX)
            pos = s['ouvert'][coin] = dict(t=t, entree=o, k=k, depart=o - k, stop=o - k, haut=o, mise=round(mise, 4))
        if pos:
            if l <= pos['stop']:
                x = min(o, pos['stop']); e = pos['entree']
                net = (x - e - FEE * (x + e)) / e
                s['capital'] = round(s['capital'] + pos['mise'] * net, 4)
                fermes.append(dict(coin=coin, entree_utc=iso(pos['t']), entree=e, stop_depart=round(pos['depart'], 4), sortie_utc=iso(t), sortie=round(x, 4),
                                   mise=round(pos['mise'], 2), gain=round(pos['mise'] * net, 2), resultat_r=round(net * e / pos['k'], 2), capital=round(s['capital'], 2)))
                del s['ouvert'][coin]
            else:
                pos['haut'] = max(pos['haut'], c); pos['stop'] = max(pos['stop'], pos['haut'] - K * atr(d, i))
        if coin not in s['ouvert'] and c > max(b[2] for b in d[i-N:i]):
            s['attente'][coin] = atr(d, i)
        s['vu'][coin] = t

def main():
    s = json.load(open(ETAT)) if os.path.exists(ETAT) else dict(capital=100.0, ouvert={}, attente={}, vu={})
    fermes = []
    for coin, p in PAIRS.items():
        avancer(coin, bougies(p), s, fermes); time.sleep(1)
    neuf = not os.path.exists(JOURNAL)
    with open(JOURNAL, 'a', newline='') as f:
        w = csv.DictWriter(f, COLS)
        if neuf: w.writeheader()
        w.writerows(fermes)
    s['note'] = 'FAUX ARGENT, aucun ordre réel'
    json.dump(s, open(ETAT, 'w'), indent=1, ensure_ascii=False)
    print('trades fermés :', len(fermes), '| ouverts :', list(s['ouvert']) or 'aucun', '| capital fictif :', round(s['capital'], 2))
if __name__ == '__main__': main()
