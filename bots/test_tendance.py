"""python3 bots/test_tendance.py : bougies inventées, résultats calculés à la main."""
import bot_tendance as b
T = b.DEBUT; H = 14400
plat = [[T + (i - 100) * H, 100, 101, 99, 100] for i in range(100)]
neufs = [[100, 103, 100, 102], [102, 111, 102, 110], [110, 111, 90, 91]]  # cassure, entrée à 102, chute
d = plat + [[T + i * H, *x] for i, x in enumerate(neufs)]
def etat(): return dict(capital=100.0, ouvert={}, attente={}, vu={})
s, f = etat(), []; b.avancer('X', d, s, f)
assert len(f) == 1 and f[0]['entree'] == 102, f
k = 3 * (13 * 2 + 3) / 14
a2 = (12 * 2 + 3 + 9) / 14
stop = 110 - 3 * a2
assert abs(f[0]['sortie'] - stop) < .001
assert abs(f[0]['resultat_r'] - (stop - 102 - .004 * (stop + 102)) / k) < .01
assert f[0]['mise'] <= 33.34
s2, f2 = etat(), []  # un passage par bougie donne la même chose qu'un seul passage
for n in range(101, 104): b.avancer('X', d[:n], s2, f2)
assert f2 == f and s2 == s
b.avancer('X', d, s2, f2); assert f2 == f  # relancer ne compte rien en double
bas = plat + [[T, 100, 103, 100, 102], [T + H, 102, 102, 80, 81]]  # stop touché tout de suite : perte limitée
s3, f3 = etat(), []; b.avancer('X', bas, s3, f3)
assert 98.5 < s3['capital'] < 99, s3
print('OK')
