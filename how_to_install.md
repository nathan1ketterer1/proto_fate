# Guide d'installation et de lancement — Aether Arena

Ce document regroupe toutes les instructions nécessaires pour installer, lancer, tester et jouer en réseau local (LAN) à **Aether Arena — Citadelle PvPvE**.

---

## 1. Prérequis

- **Système d'exploitation** : Linux (Ubuntu/Debian/Arch), Windows 10/11 ou macOS.
- **Python** : **Python 3.10, 3.11 ou 3.12 recommandé** (les binaires précompilés de `panda3d`, utilisé par `ursina`, sont disponibles directement sur ces versions).
- **Matériel** : PC avec clavier, souris et pilote graphique compatible OpenGL.
- **Réseau (pour le multijoueur)** : postes connectés sur le même réseau local (LAN / Ethernet / Wi-Fi sans isolation AP).

---

## 2. Installation des dépendances

Placez-vous dans le dossier du projet :

```bash
cd /home/nathan_nuc/.gemini/antigravity/scratch/aether_arena
```

### Sous Linux (Ubuntu / Debian)

Si `pip` ou `venv` ne sont pas encore installés sur votre système :

```bash
sudo apt update
sudo apt install -y python3-pip python3-venv
```

Créez ensuite un environnement virtuel et installez les dépendances :

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

### Sous Windows (PowerShell)

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

*(Si PowerShell bloque l'exécution du script d'activation, lancez d'abord `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` ou utilisez `.venv\Scripts\activate.bat` dans CMD.)*

### Sous macOS

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

### Dépendances installées (`requirements.txt`)

- `ursina>=7.0.0` : moteur 3D Python (inclut Panda3D).
- `Pillow>=10.0.0` : génération procédurale des textures `.png` de l'arène au premier lancement.

*(Note : les fichiers audio `.wav` sont générés automatiquement en Python pur dans `assets/audio/` lors du premier démarrage.)*

---

## 3. Lancer le jeu

Activez l'environnement virtuel si ce n'est pas déjà fait (`source .venv/bin/activate` sous Linux/macOS ou `.venv\Scripts\Activate.ps1` sous Windows), puis lancez :

```bash
python3 main.py
```

Au premier lancement, le jeu génère automatiquement les sons dans `assets/audio/` et les textures dans `assets/textures/` (environ 1 à 2 secondes). Les paramètres utilisateur sont enregistrés automatiquement dans `settings.json`.

---

## 4. Jouer en multijoueur LAN

Le jeu supporte jusqu'à **8 joueurs** en simultané (PvPvE : joueurs les uns contre les autres + ennemis IA).

### Option A : Héberger depuis l'interface du jeu (recommandé)

1. Lancez `python3 main.py` sur le PC hôte.
2. Cliquez sur **Choisir une classe** pour sélectionner `Avant-Garde`, `Éclaireur` ou `Mastodonte`.
3. Cliquez sur **Créer une partie (LAN)**.
4. L'écran affiche **Votre IP LAN à partager** (ex. `192.168.1.42`).
5. Renseignez votre pseudo, le nom de la salle, le port UDP (`7777` par défaut), le score cible (`1000` par défaut) et la durée (`300` secondes par défaut), puis cliquez sur **Lancer la partie**.

### Option B : Lancer un serveur dédié (sans fenêtre 3D)

Utile pour dédier un PC ou un terminal à l'hébergement de la partie :

```bash
python3 main.py --server --room "Tournoi EPITA" --port 7777 --score-limit 1000 --duration 300
```

Options disponibles :
- `--server` : active le mode serveur dédié headless.
- `--room` : nom de la salle visible dans la découverte LAN (défaut : `"Citadelle EPITA"`).
- `--port` : port UDP du serveur de jeu (défaut : `7777`).
- `--score-limit` : score à atteindre pour gagner (défaut : `1000`).
- `--duration` : durée de la manche en secondes (défaut : `300.0`).

### Rejoindre une partie depuis un autre PC

1. Lancez `python3 main.py` sur le PC client.
2. Cliquez sur **Rejoindre une partie (LAN)**.
3. La partie apparaît automatiquement dans **Parties détectées sur le réseau local** (sinon cliquez sur **Actualiser**).
4. Si la détection automatique est bloquée par un pare-feu ou le routeur, entrez manuellement l'**IP LAN de l'hôte** et le port (`7777`), puis cliquez sur **Connecter**.

---

## 5. Ports réseau et pare-feu

Le jeu utilise deux ports **UDP** :
- **`7777/UDP`** (ou le port personnalisé passé à `--port`) : trafic principal du jeu (mouvements, tirs, IA, score).
- **`7778/UDP`** : découverte automatique des serveurs sur le réseau local (broadcast LAN).

### Ouvrir les ports sous Linux (`ufw`)

Sur le PC qui héberge la partie :

```bash
sudo ufw allow 7777/udp
sudo ufw allow 7778/udp
```

### Sous Windows

Lors du premier lancement en tant qu'hôte, autorisez Python dans la fenêtre **Pare-feu Windows Defender** (cochez **Réseaux privés**).

---

## 6. Commandes en jeu

Les claviers **AZERTY** et **QWERTY** sont supportés simultanément sans configuration supplémentaire :

| Action | Touches |
|---|---|
| Avancer / Reculer | `Z` ou `W` / `S` (ou flèches Haut/Bas) |
| Gauche / Droite | `Q` ou `A` / `D` (ou flèches Gauche/Droite) |
| Sauter / Sprinter | `Espace` / `Shift` |
| Viser | `Souris` |
| Tirer / Attaquer | `Clic Gauche` |
| Coup rapide au corps à corps | `Clic Droit`, `F` ou `V` |
| Recharger | `R` |
| Changer d'arme (Distance / Mêlée) | `1`, `2` ou `Molette` |
| Tableau des scores | `Tab` |
| Menu Pause | `Échap` |

---

## 7. Exécuter les tests automatisés

Pour vérifier la physique, le ragdoll, le combat, l'IA PvPvE, la génération audio/textures et le multijoueur LAN en local (sans besoin de fenêtre 3D) :

```bash
cd /home/nathan_nuc/.gemini/antigravity/scratch/aether_arena
python3 -m unittest discover -s tests -v
```

---

## 8. Dépannage rapide

- **`No module named pip` ou `No module named ensurepip` (Ubuntu/Debian)** :
  Installez `sudo apt install python3-pip python3-venv`, puis recréez `.venv`.
- **Erreur d'installation de `panda3d` / `ursina` sur Python trop récent (ex. Python 3.14)** :
  Utilisez **Python 3.11 ou 3.12** pour créer le `.venv` (ex. `python3.12 -m venv .venv`), car `panda3d` fournit des wheels précompilés pour ces versions.
- **Un ami ne voit pas ma partie dans la liste LAN** :
  1. Vérifiez que vous êtes sur le même sous-réseau (pas de partage 4G séparé ni de Wi-Fi public avec isolation client).
  2. Ouvrez les ports `7777/UDP` et `7778/UDP` sur l'hôte.
  3. Utilisez la connexion directe en saisissant l'IP affichée sur l'écran **Créer une partie (LAN)** de l'hôte.
- **Problème d'affichage ou capture souris sous Linux Wayland** :
  Si la souris ne se verrouille pas correctement sous Wayland, lancez le jeu via XWayland :
  ```bash
  GDK_BACKEND=x11 python3 main.py
  ```
