"""
Vérifie une fois la playlist, et envoie un message Discord pour chaque
nouveau titre ajouté par la personne surveillée.
Exécuté automatiquement par GitHub (voir spotify.yml).
Toute la configuration vient des "Secrets" GitHub, rien n'est écrit ici.
"""

import hashlib
import json
import os
import re
import sys

import requests

CLIENT_ID = os.environ["SPOTIFY_CLIENT_ID"]
CLIENT_SECRET = os.environ["SPOTIFY_CLIENT_SECRET"]
REFRESH_TOKEN = os.environ["SPOTIFY_REFRESH_TOKEN"]
PLAYLIST_URL = os.environ["PLAYLIST_URL"]
PERSONNE_ID = os.environ["PERSONNE_ID"].strip()
DISCORD_WEBHOOK_URL = os.environ["DISCORD_WEBHOOK_URL"]

ETAT_FICHIER = "etat.json"


def obtenir_access_token():
    r = requests.post(
        "https://accounts.spotify.com/api/token",
        data={"grant_type": "refresh_token", "refresh_token": REFRESH_TOKEN},
        auth=(CLIENT_ID, CLIENT_SECRET),
        timeout=20,
    )
    r.raise_for_status()
    return r.json()["access_token"]


def identifiant_playlist(url):
    m = re.search(r"playlist[/:]([A-Za-z0-9]+)", url)
    if not m:
        sys.exit("Lien de playlist invalide.")
    return m.group(1)


def lire_titres(token, playlist_id):
    """Retourne tous les titres avec la personne qui les a ajoutés."""
    headers = {"Authorization": f"Bearer {token}"}
    url = f"https://api.spotify.com/v1/playlists/{playlist_id}/items"
    params = {"limit": 50}
    resultats = []

    while url:
        r = requests.get(url, headers=headers, params=params, timeout=20)
        r.raise_for_status()
        data = r.json()
        for entree in data.get("items", []):
            # Spotify a renommé "track" en "item" : on accepte les deux
            piste = entree.get("item") or entree.get("track")
            if not piste or not piste.get("id"):
                continue
            artistes = ", ".join(a["name"] for a in piste.get("artists", []))
            cle = f'{piste["id"]}|{entree.get("added_at")}'
            resultats.append(
                {
                    "cle": hashlib.sha256(cle.encode()).hexdigest(),
                    "nom": f'{piste["name"]} - {artistes}',
                    "par": (entree.get("added_by") or {}).get("id"),
                }
            )
        url = data.get("next")
        params = None  # l'URL "next" contient déjà les paramètres
    return resultats


def notifier(message):
    r = requests.post(
        DISCORD_WEBHOOK_URL,
        json={"content": f"🎵 **Nouveau titre ajouté**\n{message}"},
        timeout=20,
    )
    r.raise_for_status()


def main():
    token = obtenir_access_token()
    titres = lire_titres(token, identifiant_playlist(PLAYLIST_URL))
    print(f"{len(titres)} titres lus. Personne surveillée : {PERSONNE_ID}")
    for t in titres[-5:]:
        print("-", t["nom"], "| ajouté par :", t["par"])
    actuelles = {t["cle"] for t in titres}

    if os.path.exists(ETAT_FICHIER):
        with open(ETAT_FICHIER, encoding="utf-8") as f:
            vus = set(json.load(f))
    else:
        vus = None  # premier passage : on mémorise sans notifier

    if vus is None:
        print(f"Premier passage : {len(actuelles)} titres mémorisés.")
    else:
        for t in titres:
            if t["cle"] not in vus and t["par"] == PERSONNE_ID:
                notifier(t["nom"])
                print("Notification envoyée :", t["nom"])
        actuelles |= vus

    if vus is None or actuelles != vus:
        with open(ETAT_FICHIER, "w", encoding="utf-8") as f:
            json.dump(sorted(actuelles), f)


if __name__ == "__main__":
    main()
