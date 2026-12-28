"""Envoie les nouveaux signaux sur le canal ntfy. Le canal vient d'un secret GitHub, jamais du code. La mémoire de ntfy (12 h) évite les doublons."""
import datetime as dt, json, os, re, sys, urllib.request

PAGE = "https://gratistronel21-bit.github.io/marche-bitcoin-donnes/signal.html#"
CANAL = os.environ.get("CANAL", "").strip()
if not re.fullmatch(r"[A-Za-z0-9_-]{12,64}", CANAL):
    sys.exit("Le secret CANAL manque ou n'a pas la bonne forme.")


def lire(url, corps=None):
    with urllib.request.urlopen(urllib.request.Request(url, data=corps, headers={"User-Agent": "Mozilla/5.0"}), timeout=30) as f:
        return f.read().decode()


messages = [json.loads(l) for l in lire(f"https://ntfy.sh/{CANAL}/json?poll=1&since=12h").splitlines() if l]
connus = {t for m in messages for t in m.get("tags", [])}
print("messages déjà sur le canal :", len(messages))
n = 0
for e in json.load(open("data/signaux.json", encoding="utf-8"))["envois"]:
    age = (dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(e["t"])).total_seconds() / 3600
    if age > 11 or e["id"] in connus:
        continue
    m = {"topic": CANAL, "title": e["titre"], "message": e["texte"], "priority": 5 if e["force"] == "fort" else 3,
         "tags": ["green_circle" if e["sens"] == "achat" else "orange_circle", e["id"]], "click": PAGE + CANAL}
    lire("https://ntfy.sh/", json.dumps(m).encode())
    n += 1
print("alertes envoyées :", n)
