#!/usr/bin/env python3
"""Bot n°2 (FAUX ARGENT, aucun ordre réel) : FVG dans le Golden Pocket, bougies 4 h, BTC/ETH/SOL (Kraken, public).
À chaque passage : télécharge les ~720 dernières bougies, rejoue la règle FIXE depuis le début de cette fenêtre,
et ajoute à bots/journal.csv les trades fermés qui n'y sont pas déjà (clé = coin+date d'entrée). Règle A (départ, jamais retouchée) = resultat_pct ; règle B (stop à l'entrée après +1 R, ajoutée le 13 déc.) = resultat_be_pct, jouée en parallèle ; règle C (stop sous le creux de la jambe = zone de liquidité, ajoutée le 13 déc.) = resultat_c_pct (colonne vide si C n'a pas pris ce trade).
Frais 0,4 % par côté. Sorties : stop prioritaire (pessimiste), 50 % à 1,5 R, 50 % à 3 R."""
import json,csv,os,time,urllib.request,datetime as dt
HERE=os.path.dirname(os.path.abspath(__file__))
PAIRS={'BTC':'XBTUSD','ETH':'ETHUSD','SOL':'SOLUSD'}
L=5;MARGE=0.001;RR1=1.5;RR2=3.0;A=0.618;B=0.65;FEE=0.004
COLS=['coin','cote','entree_utc','heure_utc','entree','stop','risque_pct','jambe_pct','fvg_atr','mfe_r','mae_r','sortie_utc','resultat_pct','resultat_be_pct','resultat_c_pct']
def get(u):
    for _ in range(5):
        try: return json.load(urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'bot2'}),timeout=30))
        except Exception as e: err=e; time.sleep(3)
    raise err
def bougies(pair):
    r=get(f"https://api.kraken.com/0/public/OHLC?pair={pair}&interval=240")['result']
    k=[x for x in r if x!='last'][0]
    return [[int(x[0]),float(x[1]),float(x[2]),float(x[3]),float(x[4])] for x in r[k]][:-1]  # sans la bougie en cours
def iso(t): return dt.datetime.fromtimestamp(t,dt.UTC).strftime('%Y-%m-%d %H:%M')
def rejouer(coin,d,be=False,leg=False):
    n=len(d);t=[x[0] for x in d];h=[x[2] for x in d];l=[x[3] for x in d];c=[x[4] for x in d]
    PH=PL=None;uL=uH=dH=dL=None;uU=dU=False;pos=None;done=[]
    for i in range(n):
        if pos:
            g=pos['g'];e=pos['e'];sl=pos['sl'];R=pos['R']
            fav=(h[i]-e if g>0 else e-l[i])/R;adv=(e-l[i] if g>0 else h[i]-e)/R
            pos['mfe']=max(pos['mfe'],fav);pos['mae']=max(pos['mae'],adv)
            hs=l[i]<=sl if g>0 else h[i]>=sl
            hit=lambda x:(h[i]>=x if g>0 else l[i]<=x)
            if hs: pos['r']+=pos['q']*g*(sl/e-1);pos['q']=0
            else:
                if pos['q']==1 and hit(pos['t1']): pos['r']+=.5*g*(pos['t1']/e-1);pos['q']=.5
                if pos['q']==.5 and hit(pos['t2']): pos['r']+=.5*g*(pos['t2']/e-1);pos['q']=0
            if be and pos['q']>0 and pos['mfe']>=1: pos['sl']=pos['e']  # règle B : stop à l'entrée après +1 R (effet à la barre suivante)
            if pos['q']==0:
                done.append(dict(coin=coin,cote='achat' if g>0 else 'vente',entree_utc=iso(pos['t']),heure_utc=dt.datetime.fromtimestamp(pos['t'],dt.UTC).hour,
                  entree=round(e,4),stop=round(sl,4),risque_pct=round(100*R/e,2),jambe_pct=round(pos['leg'],2),fvg_atr=round(pos['fa'],2),
                  mfe_r=round(pos['mfe'],2),mae_r=round(pos['mae'],2),sortie_utc=iso(t[i]),resultat_pct=round(100*(pos['r']-2*FEE),2)));pos=None
        if i>=2*L:
            k=i-L
            if h[k]==max(h[k-L:i+1]) and h[k]>max(h[k-L:k]): PH=h[k]
            if l[k]==min(l[k-L:i+1]) and l[k]<min(l[k-L:k]): PL=l[k]
        if i<14: continue
        if PH is not None and c[i]>PH>=c[i-1] and PL is not None and PL<PH: uL=PL;uH=h[i];uU=False
        elif uL is not None:
            uH=max(uH,h[i])
            if c[i]<uL: uL=uH=None
        if PL is not None and c[i]<PL<=c[i-1] and PH is not None and PH>PL: dH=PH;dL=l[i];dU=False
        elif dH is not None:
            dL=min(dL,l[i])
            if c[i]>dH: dH=dL=None
        if pos: continue
        atr=sum(h[j]-l[j] for j in range(i-13,i+1))/14
        if uL is not None and not uU and l[i]>h[i-2]:
            r=uH-uL
            if h[i-2]<=uH-A*r and l[i]>=uH-B*r:
                sl=(uL*(1-MARGE) if leg else l[i-1]*(1-MARGE));R=c[i]-sl
                if R>0: pos=dict(g=1,e=c[i],sl=sl,R=R,t1=c[i]+RR1*R,t2=c[i]+RR2*R,q=1,r=0.0,t=t[i],mfe=0,mae=0,leg=100*r/c[i],fa=(l[i]-h[i-2])/atr);uU=True
        elif dH is not None and not dU and h[i]<l[i-2]:
            r=dH-dL
            if l[i-2]>=dL+A*r and h[i]<=dL+B*r:
                sl=(dH*(1+MARGE) if leg else h[i-1]*(1+MARGE));R=sl-c[i]
                if R>0: pos=dict(g=-1,e=c[i],sl=sl,R=R,t1=c[i]-RR1*R,t2=c[i]-RR2*R,q=1,r=0.0,t=t[i],mfe=0,mae=0,leg=100*r/c[i],fa=(l[i-2]-h[i])/atr);dU=True
    return done,pos
def main():
    f=os.path.join(HERE,'journal.csv');vus=set();rows=[]
    if os.path.exists(f): rows=list(csv.DictReader(open(f)));vus={(r['coin'],r['entree_utc']) for r in rows}
    ouvert={};nouveaux=0
    for coin,p in PAIRS.items():
        d=bougies(p);done,pos=rejouer(coin,d);doneB,_=rejouer(coin,d,True);doneC,_=rejouer(coin,d,False,True)
        RC={x['entree_utc']:x['resultat_pct'] for x in doneC}
        RB={x['entree_utc']:x['resultat_pct'] for x in doneB}
        for r in done:
            r['resultat_be_pct']=RB.get(r['entree_utc'],'');r['resultat_c_pct']=RC.get(r['entree_utc'],'')
            if (r['coin'],r['entree_utc']) not in vus: rows.append({k:str(v) for k,v in r.items()});vus.add((r['coin'],r['entree_utc']));nouveaux+=1
        if pos: ouvert[coin]=dict(cote='achat' if pos['g']>0 else 'vente',entree_utc=iso(pos['t']),entree=pos['e'],stop=pos['sl'],tp1=pos['t1'],tp2=pos['t2'])
        time.sleep(1)
    rows.sort(key=lambda r:r['entree_utc'])
    w=csv.DictWriter(open(f,'w',newline=''),fieldnames=COLS);w.writeheader();w.writerows(rows)
    json.dump({'maj_utc':iso(time.time()),'ouvert':ouvert,'trades_fermes':len(rows),'note':'FAUX ARGENT, aucun ordre réel'},open(os.path.join(HERE,'etat.json'),'w'),indent=1,ensure_ascii=False)
    print('nouveaux trades fermés:',nouveaux,'| total:',len(rows),'| ouverts:',ouvert or 'aucun')
if __name__=='__main__': main()
