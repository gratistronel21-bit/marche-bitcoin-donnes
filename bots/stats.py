#!/usr/bin/env python3
"""Statistiques du bot n°2 : lit bots/journal.csv. Coupe par côté, heure, taille du FVG, jambe, risque. Honnête : <30 trades = rien de conclu."""
import csv,os,statistics as st
f=os.path.join(os.path.dirname(os.path.abspath(__file__)),'journal.csv')
R=list(csv.DictReader(open(f)))
for r in R:
    for k in('resultat_pct','fvg_atr','jambe_pct','risque_pct','mfe_r','mae_r','heure_utc'): r[k]=float(r[k])
def resume(nom,x):
    if not x: return
    g=sum(r['resultat_pct']>0 for r in x)
    print(f"{nom:28} n={len(x):3} gagnants={100*g/len(x):4.0f}% moy={st.mean(r['resultat_pct'] for r in x):6.2f}% méd={st.median(r['resultat_pct'] for r in x):6.2f}%")
NEUFS=[r for r in R if r['entree_utc']>='2026-12-13 20:00']  # le bot a démarré le 13 déc. : avant, c'est du passé rejoué
print('Trades fermés :',len(R),'| dont vraiment neufs :',len(NEUFS),'(sous 30 neufs : rien de conclu)')
if R: print(f"Par mise risquée : {st.mean(r['resultat_pct']/r['risque_pct'] for r in R):+.2f} R par trade")
resume('TOUS',R)
for k in('achat','vente'): resume('côté '+k,[r for r in R if r['cote']==k])
for k in('BTC','ETH','SOL'): resume(k,[r for r in R if r['coin']==k])
for nom,fn in(('FVG petit (<0,5 ATR)',lambda r:r['fvg_atr']<.5),('FVG moyen (0,5-1)',lambda r:.5<=r['fvg_atr']<1),('FVG gros (>=1)',lambda r:r['fvg_atr']>=1),
  ('heure 0-7 UTC',lambda r:r['heure_utc']<8),('heure 8-15 UTC',lambda r:8<=r['heure_utc']<16),('heure 16-23 UTC',lambda r:r['heure_utc']>=16),
  ('stop serré (<1,5 %)',lambda r:r['risque_pct']<1.5),('stop large (>=1,5 %)',lambda r:r['risque_pct']>=1.5)): resume(nom,[r for r in R if fn(r)])
if R:
    print('\nOù on aurait pu mieux se placer (en R, moyenne) :')
    print(f" mouvement max en notre faveur : {st.mean(r['mfe_r'] for r in R):.2f} R | max contre nous : {st.mean(r['mae_r'] for r in R):.2f} R")
    perd=[r for r in R if r['resultat_pct']<0]
    if perd: print(f" parmi les {len(perd)} perdants, {sum(r['mfe_r']>=1 for r in perd)} avaient d'abord donné +1 R (sortie plus tôt ?)")
