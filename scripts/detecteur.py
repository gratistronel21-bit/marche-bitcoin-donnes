"""Prépare les données du moteur, lance le détecteur de chance (C++) et écrit data/hasard.json."""
import datetime, json, subprocess, sys, tempfile
import numpy as np
import pandas as pd
import moteur

ESSAIS = 3000


def main():
    D = pd.read_pickle(sys.argv[1]) if len(sys.argv) > 1 else moteur.charger()
    F = moteur.indicateurs(D)
    F = F[sorted(F.columns)]
    lp = np.log(D.PriceUSD)
    futur = lp.shift(-90) - lp
    T = F.copy()
    T.insert(0, "futur", futur)
    T.insert(0, "jour", (F.index - pd.Timestamp("1970-01-01")).days)
    T["choix"] = F.index.isin(pd.date_range("2016-01-01", F.index[-1], freq="6MS")).astype(int)
    with tempfile.TemporaryDirectory() as d:
        T.to_csv(f"{d}/t.csv", header=False, index=False, float_format="%.17g")
        subprocess.run(["g++", "-O2", "-o", f"{d}/detecteur", "scripts/detecteur.cpp"], check=True)
        r = json.loads(subprocess.run([f"{d}/detecteur", f"{d}/t.csv", str(ESSAIS)], check=True, capture_output=True, text=True).stdout)
    # contrôle : le C++ doit retrouver le résultat du moteur Python
    python = moteur.bilan(moteur.voter(F, futur, 90)[0], futur, 90)["auc"]
    if abs(python - r["auc"]) > 0.006:
        sys.exit(f"Le C++ ({r['auc']}) ne retrouve pas le moteur Python ({python}).")
    r["maj"] = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="minutes")
    r["auc_python"] = python
    with open("data/hasard.json", "w", encoding="utf-8") as f:
        json.dump(r, f, ensure_ascii=False, indent=1)
    print(json.dumps(r))


if __name__ == "__main__":
    main()
