import io
import json
import os
import shutil
import sys
import queue
import tempfile
import threading
import time
import traceback
import urllib.request
import zipfile


# ======================================================================
# AMORÇAGE — doit s'exécuter AVANT « import yt_dlp »
#
# yt-dlp est délibérément tenu HORS de l'exe : il est chargé depuis un
# dossier « ytdlp\ » posé à côté. C'est ce qui permet de le mettre à jour
# depuis l'interface sans recompiler quoi que ce soit.
#
# La copie figée par PyInstaller ne conviendrait pas : son importateur
# interne passe avant sys.path, une version posée à côté serait ignorée.
# ======================================================================

def dossier_application():
    """Dossier de l'exe (ou du script en développement)."""
    return os.path.dirname(os.path.abspath(sys.argv[0]))


def dossier_ytdlp():
    return os.path.join(dossier_application(), "ytdlp")


def _amorcer_ytdlp():
    """Rend le yt-dlp externe importable, et achève une mise à jour en attente.

    Le remplacement se fait ici plutôt qu'au moment du téléchargement : le
    processus qui tourne a déjà yt_dlp chargé en mémoire, et renommer des
    dossiers au démarrage évite tout conflit de fichiers verrouillés.
    """
    base = dossier_ytdlp()
    actuel = os.path.join(base, "yt_dlp")
    neuf = os.path.join(base, "yt_dlp.new")
    ancien = os.path.join(base, "yt_dlp.old")

    if os.path.isdir(neuf):
        try:
            shutil.rmtree(ancien, ignore_errors=True)
            if os.path.isdir(actuel):
                os.rename(actuel, ancien)
            os.rename(neuf, actuel)
            shutil.rmtree(ancien, ignore_errors=True)
        except OSError:
            pass  # journalisé plus tard : le journal n'existe pas encore ici

    if os.path.isdir(actuel) and base not in sys.path:
        sys.path.insert(0, base)


_amorcer_ytdlp()

import customtkinter as ctk
from tkinter import filedialog, messagebox

try:
    import yt_dlp
except ImportError as _e:
    # yt-dlp vit hors de l'exe : si le dossier a été déplacé ou supprimé,
    # mieux vaut une explication qu'un plantage muet au lancement.
    import tkinter as _tk
    _racine = _tk.Tk()
    _racine.withdraw()
    messagebox.showerror(
        "yt-dlp introuvable",
        f"Le moteur de téléchargement est absent.\n\n"
        f"Il doit se trouver dans :\n{os.path.join(dossier_ytdlp(), 'yt_dlp')}\n\n"
        f"Ce dossier accompagne l'exécutable et ne doit pas en être séparé.\n\n"
        f"Détail : {_e}")
    sys.exit(1)

# --- Configuration Globale ---
ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("blue")

# ----------------------------------------------------------------------
# RÉGLAGES — les quatre valeurs qu'on peut vouloir adapter.
# ----------------------------------------------------------------------

# Dossier de destination au tout premier lancement. Laisser à None pour
# utiliser le dossier Téléchargements de l'utilisateur. Ensuite, le choix
# fait dans l'interface est mémorisé dans config.json.
DOSSIER_INITIAL = None

# Navigateur dans lequel lire les cookies quand l'option est activée.
# yt-dlp accepte : firefox, chrome, chromium, edge, brave, opera, vivaldi,
# safari, whale.
NAVIGATEUR_COOKIES = "firefox"

# Nombre de relances quand YouTube coupe en cours de téléchargement (HTTP 403).
MAX_TENTATIVES = 4

# Langues de sous-titres récupérées quand l'option est cochée.
LANGUES_SOUS_TITRES = ["fr", "en"]

# Usage des cookies du navigateur. Certaines vidéos exigent une session
# authentifiée (PO Token) : YouTube ne sert que quelques Mo à une requête
# anonyme puis renvoie un 403. Le compromis est explicite car l'authentification
# rend le téléchargement rattachable au compte Google.
COOKIES_JAMAIS = "Jamais (anonyme)"
COOKIES_SECOURS = "En secours (après un 403)"
COOKIES_TOUJOURS = "Toujours (aucun essai perdu)"
MODES_COOKIES = (COOKIES_JAMAIS, COOKIES_SECOURS, COOKIES_TOUJOURS)


def fichier_inscriptible(nom, defaut_temp=True):
    """Chemin à côté de l'exe ; repli sur le dossier temp si non inscriptible."""
    candidat = os.path.join(dossier_application(), nom)
    try:
        with open(candidat, "a", encoding="utf-8"):
            pass
        return candidat
    except OSError:
        if not defaut_temp:
            return None
        return os.path.join(tempfile.gettempdir(), nom)


LOG_FILE = fichier_inscriptible("media_downloader.log")
CONFIG_FILE = os.path.join(dossier_application(), "config.json")


def log(message):
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} | {message}"
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass


def charger_config():
    """Préférences de la session précédente. Un fichier absent ou corrompu
    n'est pas une erreur : on repart simplement sur les valeurs par défaut."""
    try:
        with open(CONFIG_FILE, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def sauver_config(data):
    try:
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
    except OSError as e:
        log(f"sauvegarde de la config impossible : {e}")


def dossier_par_defaut():
    """Dossier de destination initial.

    Modifiable dans l'interface (bouton Parcourir) et mémorisé ensuite dans
    config.json : cette valeur ne sert qu'au tout premier lancement.
    """
    if DOSSIER_INITIAL and os.path.isdir(DOSSIER_INITIAL):
        return DOSSIER_INITIAL
    return os.path.expanduser("~/Downloads")


class YtDlpLogger:
    """Redirige les messages internes de yt-dlp vers le journal."""

    def debug(self, msg):
        if not msg.startswith("[debug] "):
            log(f"[yt-dlp] {msg}")

    def info(self, msg):
        log(f"[yt-dlp] {msg}")

    def warning(self, msg):
        log(f"[yt-dlp][alerte] {msg}")

    def error(self, msg):
        log(f"[yt-dlp][ERREUR] {msg}")


def normaliser_version(v):
    """« 2026.07.04 » et « 2026.7.4 » désignent la même version : yt-dlp
    remplit de zéros, PyPI non. Comparer les chaînes brutes annoncerait une
    fausse mise à jour à chaque démarrage."""
    morceaux = []
    for p in str(v).split("."):
        # Renvoie toujours un tuple d'entiers : comparer un tuple à une chaîne
        # lèverait un TypeError sur une version au format inattendu.
        morceaux.append(int(p) if p.isdigit() else 0)
    return tuple(morceaux)


def infos_pypi_yt_dlp(timeout=20):
    """Métadonnées PyPI de yt-dlp : version publiée et URL de la roue."""
    requete = urllib.request.Request(
        "https://pypi.org/pypi/yt-dlp/json",
        headers={"User-Agent": "MediaDownloader/1.4"})
    with urllib.request.urlopen(requete, timeout=timeout) as reponse:
        data = json.load(reponse)

    roue = next((f for f in data["urls"] if f["packagetype"] == "bdist_wheel"), None)
    return data["info"]["version"], (roue or {}).get("url"), (roue or {}).get("size")


def installer_yt_dlp(progression=None, timeout=120):
    """Télécharge la dernière roue yt-dlp et la dépose à côté de l'exe.

    La roue est un simple zip de fichiers .py (`py3-none-any`) : il suffit
    d'en extraire le paquet `yt_dlp`. Rien n'est compilé, rien n'est installé
    au sens système — d'où la possibilité de mettre à jour sans recompiler.

    Le nouveau paquet est déposé sous « yt_dlp.new » et n'est activé qu'au
    redémarrage suivant, par _amorcer_ytdlp(). Le processus courant a déjà
    l'ancien yt_dlp en mémoire : le remplacer à chaud n'aurait aucun effet
    et risquerait de casser un téléchargement en cours.
    """
    def dire(msg):
        log(msg)
        if progression:
            progression(msg)

    version, url_roue, taille = infos_pypi_yt_dlp()
    if not url_roue:
        raise RuntimeError("aucune roue trouvée sur PyPI")

    dire(f"Téléchargement de yt-dlp {version} ({round((taille or 0) / 1024 / 1024, 1)} Mo)...")

    base = dossier_ytdlp()
    os.makedirs(base, exist_ok=True)
    destination = os.path.join(base, "yt_dlp.new")

    requete = urllib.request.Request(url_roue, headers={"User-Agent": "MediaDownloader/1.4"})
    with urllib.request.urlopen(requete, timeout=timeout) as reponse:
        contenu = reponse.read()

    dire("Extraction...")
    shutil.rmtree(destination, ignore_errors=True)
    temporaire = destination + ".tmp"
    shutil.rmtree(temporaire, ignore_errors=True)
    os.makedirs(temporaire, exist_ok=True)

    with zipfile.ZipFile(io.BytesIO(contenu)) as archive:
        membres = [n for n in archive.namelist() if n.startswith("yt_dlp/")]
        if not membres:
            raise RuntimeError("la roue ne contient pas de paquet yt_dlp")
        archive.extractall(temporaire, members=membres)

    # Extraction terminée sans erreur : on la promeut en « .new », que
    # l'amorçage activera au prochain lancement.
    os.rename(os.path.join(temporaire, "yt_dlp"), destination)
    shutil.rmtree(temporaire, ignore_errors=True)

    dire(f"yt-dlp {version} installé — actif au prochain démarrage.")
    return version


def version_yt_dlp_disponible(timeout=8):
    """Dernière version publiée de yt-dlp, ou None si la vérification échoue.

    yt-dlp est figé dans l'exe à la compilation, alors que YouTube change ses
    protections en permanence. Sans ce contrôle, l'outil finit par tomber en
    panne sans que rien n'indique que la cause est une version périmée.
    """
    try:
        requete = urllib.request.Request(
            "https://pypi.org/pypi/yt-dlp/json",
            headers={"User-Agent": "MediaDownloader/1.1"})
        with urllib.request.urlopen(requete, timeout=timeout) as reponse:
            return json.load(reponse)["info"]["version"]
    except Exception as e:
        log(f"verification de version impossible : {e}")
        return None


def ensure_deno_on_path():
    """Rend Deno joignable par yt-dlp.

    yt-dlp a besoin d'un moteur JavaScript pour déchiffrer les URLs de flux
    YouTube. Sans lui il se rabat sur des clients d'API dont les URLs cassent
    en cours de téléchargement (HTTP 403). Winget ajoute bien Deno au PATH,
    mais un processus lancé avant la mise à jour ne le verrait pas : on ajoute
    donc le dossier nous-mêmes s'il manque.
    """
    local = os.environ.get("LOCALAPPDATA", "")
    profil = os.environ.get("USERPROFILE", "")
    candidats = [
        os.path.join(local, "Microsoft", "WinGet", "Packages",
                     "DenoLand.Deno_Microsoft.Winget.Source_8wekyb3d8bbwe"),
        os.path.join(local, "Microsoft", "WinGet", "Links"),
        os.path.join(profil, ".deno", "bin"),
    ]
    for dossier in candidats:
        if dossier and os.path.isfile(os.path.join(dossier, "deno.exe")):
            chemin = os.environ.get("PATH", "")
            if dossier not in chemin:
                os.environ["PATH"] = dossier + os.pathsep + chemin
            return os.path.join(dossier, "deno.exe")
    return None


def kill_child_processes(timeout=3):
    """Termine tout processus lancé par l'app (ffmpeg surtout).

    Sans ça, fermer la fenêtre laisse ffmpeg tourner en orphelin : il continue
    de consommer le CPU et garde le dossier de travail verrouillé.
    """
    try:
        import psutil
    except ImportError:
        log("psutil absent : impossible de couper les processus enfants")
        return

    try:
        enfants = psutil.Process(os.getpid()).children(recursive=True)
    except psutil.Error as e:
        log(f"enumeration des enfants impossible : {e}")
        return

    if not enfants:
        return

    log(f"arret de {len(enfants)} processus enfant(s)")
    for enfant in enfants:
        try:
            enfant.terminate()
        except psutil.Error:
            pass

    _, encore_vivants = psutil.wait_procs(enfants, timeout=timeout)
    for enfant in encore_vivants:
        try:
            enfant.kill()
        except psutil.Error:
            pass


def find_ffmpeg():
    """Cherche le ffmpeg.exe du projet en remontant depuis l'emplacement de
    l'app, sinon retombe sur le PATH système."""
    courant = dossier_application()
    for _ in range(4):
        if os.path.isfile(os.path.join(courant, "ffmpeg.exe")):
            return courant
        parent = os.path.dirname(courant)
        if parent == courant:
            break
        courant = parent
    return None


def format_speed(speed):
    if not speed:
        return "N/A"
    return f"{speed / 1024 / 1024:.2f} MiB/s"


def format_eta(eta):
    if eta is None:
        return "N/A"
    m, s = divmod(int(eta), 60)
    h, m = divmod(m, 60)
    if h:
        return f"{h:02d}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


class ArretDemande(Exception):
    """Levée depuis le hook de progression pour interrompre yt-dlp net."""


class YoutubeDLSousTitresFacultatifs(yt_dlp.YoutubeDL):
    """Un sous-titre refusé (HTTP 429 le plus souvent) ne doit pas faire
    perdre la vidéo : yt-dlp les télécharge AVANT elle et traite l'échec comme
    fatal. `ignoreerrors` n'est forcé que pendant cette étape, pour que les
    erreurs sur la vidéo elle-même continuent de remonter."""

    def __init__(self, params, sous_titres_manquants):
        super().__init__(params)
        self._sous_titres_manquants = sous_titres_manquants

    def _write_subtitles(self, info_dict, filename):
        ancien = self.params.get('ignoreerrors')
        self.params['ignoreerrors'] = True
        try:
            resultat = super()._write_subtitles(info_dict, filename)
        finally:
            self.params['ignoreerrors'] = ancien
        for langue, infos in (info_dict.get('requested_subtitles') or {}).items():
            if not infos.get('filepath'):
                self._sous_titres_manquants.add(
                    f"{info_dict.get('title') or info_dict.get('id')} ({langue})")
        return resultat


class YtDlpApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("Media Downloader - yt-dlp (sans réencodage)")
        self.geometry("760x760")
        self.minsize(640, 640)

        self.ffmpeg_dir = find_ffmpeg()
        self.deno_path = ensure_deno_on_path()
        log(f"demarrage | yt-dlp={yt_dlp.version.__version__} "
            f"depuis {os.path.dirname(yt_dlp.__file__)} | "
            f"ffmpeg={self.ffmpeg_dir} | deno={self.deno_path or 'ABSENT'}")

        self.config_data = charger_config()
        dossier = self.config_data.get("dossier")
        self.download_folder = dossier if dossier and os.path.isdir(dossier) else dossier_par_defaut()

        self.download_queue = queue.Queue()
        self.is_downloading = False
        self.had_errors = False
        self.error_details = []
        self.sous_titres_manquants = set()
        self.closing = False
        self.stop_requested = False

        self._build_ui()
        self.protocol("WM_DELETE_WINDOW", self.on_close)

        # Contrôle de version en tâche de fond : ne doit jamais retarder
        # l'ouverture de la fenêtre ni la faire échouer si le réseau est coupé.
        threading.Thread(target=self._verifier_version, daemon=True).start()

    # ------------------------------------------------------------------
    # Cycle de vie
    # ------------------------------------------------------------------
    def on_close(self):
        """Fermer la fenêtre coupe tout : le thread s'arrête et ffmpeg est tué."""
        self.closing = True
        self.stop_requested = True
        self._sauver_preferences()
        kill_child_processes()
        try:
            self.destroy()
        finally:
            # Le thread de téléchargement est daemon, mais os._exit garantit
            # qu'aucun reliquat ne survit à la fermeture.
            os._exit(0)

    def _sauver_preferences(self):
        sauver_config({
            "dossier": self.download_folder,
            "format": self.format_option.get(),
            "qualite": self.quality_option.get(),
            "sous_titres": bool(self.subs_var.get()),
            "cookies_mode": self.cookies_option.get(),
        })

    def _verifier_version(self):
        installee = yt_dlp.version.__version__
        derniere = version_yt_dlp_disponible()
        if not derniere:
            self.safe_ui_update(self.version_label.configure,
                                text=f"yt-dlp {installee}", text_color="gray")
            return
        log(f"yt-dlp installe={installee} | dernier publie={derniere}")
        if normaliser_version(derniere) > normaliser_version(installee):
            self.safe_ui_update(
                self.version_label.configure,
                text=f"⚠ yt-dlp {installee} — version {derniere} disponible",
                text_color="#E67E22")
            self.safe_ui_update(self.update_btn.configure,
                                text=f"⭳ Mettre à jour ({derniere})",
                                fg_color="#E67E22", hover_color="#D35400")
        else:
            self.safe_ui_update(self.version_label.configure,
                                text=f"yt-dlp {installee} — à jour", text_color="gray")

    def lancer_mise_a_jour(self):
        """Télécharge la dernière version de yt-dlp, sans recompilation."""
        if self.is_downloading:
            messagebox.showwarning(
                "Impossible",
                "Un téléchargement est en cours. Attendez la fin avant de mettre à jour.")
            return
        self.update_btn.configure(state="disabled", text="Mise à jour...")
        threading.Thread(target=self._thread_mise_a_jour, daemon=True).start()

    def _thread_mise_a_jour(self):
        try:
            version = installer_yt_dlp(
                progression=lambda m: self.safe_ui_update(
                    self.version_label.configure, text=m, text_color="gray"))
        except Exception as e:
            log(f"ECHEC mise a jour yt-dlp : {e}\n{traceback.format_exc()}")
            self.safe_ui_update(self._fin_mise_a_jour, None, str(e))
            return
        self.safe_ui_update(self._fin_mise_a_jour, version, None)

    def _fin_mise_a_jour(self, version, erreur):
        self.update_btn.configure(state="normal")
        if erreur:
            self.update_btn.configure(text="⭳ Mettre à jour yt-dlp")
            self.version_label.configure(
                text=f"Échec de la mise à jour — voir le journal", text_color="#C0392B")
            messagebox.showerror(
                "Mise à jour impossible",
                f"{erreur}\n\nLa version actuelle reste utilisable.\n\nJournal :\n{LOG_FILE}")
            return

        self.update_btn.configure(text="Redémarrer pour appliquer",
                                  fg_color="#27AE60", hover_color="#1E8449")
        self.version_label.configure(
            text=f"yt-dlp {version} installé — actif au redémarrage", text_color="#27AE60")
        messagebox.showinfo(
            "Mise à jour terminée",
            f"yt-dlp {version} a été installé.\n\n"
            "Fermez et rouvrez l'application pour l'utiliser.\n"
            "Aucune recompilation n'est nécessaire.")

    # ------------------------------------------------------------------
    # Interface
    # ------------------------------------------------------------------
    def _build_ui(self):
        self.title_label = ctk.CTkLabel(self, text="📥 Media Downloader",
                                        font=ctk.CTkFont(size=24, weight="bold"))
        self.title_label.pack(pady=(20, 2))

        self.version_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.version_frame.pack(pady=(0, 8))

        self.version_label = ctk.CTkLabel(
            self.version_frame, text=f"yt-dlp {yt_dlp.version.__version__}",
            font=ctk.CTkFont(size=11), text_color="gray")
        self.version_label.pack(side="left", padx=(0, 10))

        self.update_btn = ctk.CTkButton(
            self.version_frame, text="⭳ Mettre à jour yt-dlp", width=180, height=24,
            font=ctk.CTkFont(size=11), command=self.lancer_mise_a_jour)
        self.update_btn.pack(side="left")

        # URL
        self.url_frame = ctk.CTkFrame(self)
        self.url_frame.pack(fill="x", padx=20, pady=5)

        self.url_entry = ctk.CTkEntry(
            self.url_frame, placeholder_text="Collez le lien de la vidéo ou playlist...", height=35)
        self.url_entry.pack(side="left", padx=10, pady=10, fill="x", expand=True)
        self.url_entry.bind("<Return>", lambda _e: self.add_to_queue())

        self.add_btn = ctk.CTkButton(self.url_frame, text="+ Ajouter à la file",
                                     width=130, command=self.add_to_queue)
        self.add_btn.pack(side="right", padx=10, pady=10)

        # Options
        self.options_frame = ctk.CTkFrame(self)
        self.options_frame.pack(fill="x", padx=20, pady=10)

        ctk.CTkLabel(self.options_frame, text="Format :").grid(
            row=0, column=0, padx=10, pady=10, sticky="w")
        self.format_option = ctk.CTkOptionMenu(
            self.options_frame, values=["MP4 (H.264)", "MP4 (AV1)", "Audio (MP3)"],
            width=180, command=self.toggle_quality_state)
        self.format_option.grid(row=0, column=1, padx=10, pady=10)

        ctk.CTkLabel(self.options_frame, text="Qualité :").grid(
            row=0, column=2, padx=10, pady=10, sticky="w")
        self.quality_option = ctk.CTkOptionMenu(
            self.options_frame, values=["Meilleure", "1080p", "720p", "480p"], width=110)
        self.quality_option.grid(row=0, column=3, padx=10, pady=10)

        self.subs_var = ctk.BooleanVar(value=bool(self.config_data.get("sous_titres", False)))
        self.subs_check = ctk.CTkCheckBox(
            self.options_frame,
            text=f"Intégrer les sous-titres ({'/'.join(LANGUES_SOUS_TITRES)})",
            variable=self.subs_var)
        self.subs_check.grid(row=1, column=0, columnspan=4, padx=10, pady=(0, 2), sticky="w")

        ctk.CTkLabel(self.options_frame,
                     text=f"Cookies {NAVIGATEUR_COOKIES.capitalize()} :").grid(
            row=2, column=0, padx=10, pady=(0, 12), sticky="w")
        self.cookies_option = ctk.CTkOptionMenu(
            self.options_frame, values=list(MODES_COOKIES), width=180)
        self.cookies_option.grid(row=2, column=1, padx=10, pady=(0, 12))
        ctk.CTkLabel(
            self.options_frame,
            text="« Toujours » évite l'échec préalable, mais identifie ton compte Google.",
            font=ctk.CTkFont(size=11), text_color="gray").grid(
            row=2, column=2, columnspan=2, padx=10, pady=(0, 12), sticky="w")

        # Restaure les choix précédents
        fmt_sauve = self.config_data.get("format")
        if fmt_sauve in ("MP4 (H.264)", "MP4 (AV1)", "Audio (MP3)"):
            self.format_option.set(fmt_sauve)
        qual_sauve = self.config_data.get("qualite")
        if qual_sauve in ("Meilleure", "1080p", "720p", "480p"):
            self.quality_option.set(qual_sauve)
        mode_sauve = self.config_data.get("cookies_mode")
        self.cookies_option.set(mode_sauve if mode_sauve in MODES_COOKIES else COOKIES_JAMAIS)
        self.toggle_quality_state(self.format_option.get())

        # Dossier
        self.folder_frame = ctk.CTkFrame(self)
        self.folder_frame.pack(fill="x", padx=20, pady=5)

        self.folder_label = ctk.CTkLabel(
            self.folder_frame, text=f"Dossier : {self.truncate_path(self.download_folder)}")
        self.folder_label.pack(side="left", padx=10, pady=10)

        self.folder_btn = ctk.CTkButton(self.folder_frame, text="Parcourir",
                                        width=100, command=self.browse_folder)
        self.folder_btn.pack(side="right", padx=10, pady=10)

        # File d'attente
        self.queue_frame = ctk.CTkFrame(self)
        self.queue_frame.pack(fill="both", expand=True, padx=20, pady=10)

        ctk.CTkLabel(self.queue_frame, text="File d'attente :",
                     font=ctk.CTkFont(size=14, weight="bold")).pack(
            anchor="w", padx=10, pady=(10, 0))

        self.queue_listbox = ctk.CTkTextbox(self.queue_frame, height=140, state="disabled",
                                            font=ctk.CTkFont(size=12))
        self.queue_listbox.pack(fill="both", expand=True, padx=10, pady=5)

        # Progression
        self.progress_frame = ctk.CTkFrame(self)
        self.progress_frame.pack(fill="x", padx=20, pady=5)

        self.status_label = ctk.CTkLabel(self.progress_frame, text="En attente...",
                                         font=ctk.CTkFont(size=12))
        self.status_label.pack(anchor="w", padx=10, pady=(10, 2))

        self.progress_bar = ctk.CTkProgressBar(self.progress_frame)
        self.progress_bar.pack(fill="x", padx=10, pady=(2, 10))
        self.progress_bar.set(0)

        # Boutons
        self.btn_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.btn_frame.pack(fill="x", padx=20, pady=15)

        self.clear_btn = ctk.CTkButton(self.btn_frame, text="Vider la liste",
                                       fg_color="#C0392B", hover_color="#E74C3C",
                                       command=self.clear_queue)
        self.clear_btn.pack(side="left", padx=(0, 5), fill="x", expand=True)

        self.start_btn = ctk.CTkButton(self.btn_frame, text="▶ Lancer la file d'attente",
                                       font=ctk.CTkFont(size=14, weight="bold"), height=40,
                                       command=self.start_queue_processing)
        self.start_btn.pack(side="right", padx=(5, 0), fill="x", expand=True)

        self.update_queue_display()

        if not self.ffmpeg_dir:
            self.status_label.configure(text="⚠ ffmpeg.exe introuvable, utilisation du PATH système.")

    # ------------------------------------------------------------------
    # Utilitaires
    # ------------------------------------------------------------------
    def truncate_path(self, path, max_len=45):
        return path if len(path) <= max_len else "..." + path[-max_len:]

    def safe_ui_update(self, func, *args, **kwargs):
        # tkinter.after() ne transmet pas de kwargs : on encapsule dans un lambda.
        if self.closing:
            return
        self.after(0, lambda: func(*args, **kwargs))

    def browse_folder(self):
        choisi = filedialog.askdirectory(initialdir=self.download_folder)
        if choisi:
            self.download_folder = choisi
            self.folder_label.configure(text=f"Dossier : {self.truncate_path(choisi)}")
            self._sauver_preferences()

    def toggle_quality_state(self, choix):
        audio_seul = choix == "Audio (MP3)"
        self.quality_option.configure(state="disabled" if audio_seul else "normal")
        # Les sous-titres n'ont aucun sens dans un MP3.
        self.subs_check.configure(state="disabled" if audio_seul else "normal")

    # ------------------------------------------------------------------
    # File d'attente
    # ------------------------------------------------------------------
    def add_to_queue(self):
        url = self.url_entry.get().strip()
        if not url:
            messagebox.showwarning("Attention", "Veuillez entrer une URL valide.")
            return

        item = {
            'url': url,
            'format': self.format_option.get(),
            'quality': self.quality_option.get(),
            'folder': self.download_folder,
            'sous_titres': bool(self.subs_var.get()),
            'cookies_mode': self.cookies_option.get(),
            'titre': None,          # rempli par l'analyse en tâche de fond
            'playlist': False,
            'nb_videos': 0,
        }

        self.download_queue.put(item)
        self.url_entry.delete(0, 'end')
        self.update_queue_display()
        self._sauver_preferences()

        # L'analyse interroge le réseau : jamais dans le thread de l'interface.
        threading.Thread(target=self._analyser_url, args=(item,), daemon=True).start()

    def _analyser_url(self, item):
        """Récupère titre et nature (vidéo seule ou playlist) pour l'affichage.

        `extract_flat` évite de résoudre chaque vidéo d'une playlist : on veut
        seulement savoir combien il y en a, pas leurs URLs de flux.
        """
        opts = {
            'quiet': True, 'no_warnings': True, 'skip_download': True,
            'extract_flat': 'in_playlist', 'nocheckcertificate': True,
            'logger': YtDlpLogger(),
        }
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(item['url'], download=False)
        except Exception as e:
            log(f"analyse impossible pour {item['url']} : {e}")
            item['titre'] = "(analyse impossible)"
            self.safe_ui_update(self.update_queue_display)
            return

        if info.get('_type') == 'playlist':
            item['playlist'] = True
            item['nb_videos'] = len(info.get('entries') or [])
            item['titre'] = info.get('title') or "playlist"
        else:
            item['titre'] = info.get('title') or item['url']

        log(f"analyse : {item['titre']} | playlist={item['playlist']} | {item['nb_videos']} video(s)")
        self.safe_ui_update(self.update_queue_display)

    def update_queue_display(self):
        self.queue_listbox.configure(state="normal")
        self.queue_listbox.delete("1.0", "end")

        items = list(self.download_queue.queue)
        if not items:
            self.queue_listbox.insert("1.0", "La file d'attente est vide.\n")
        else:
            for idx, item in enumerate(items, 1):
                fmt = item['format']
                qual = "Audio" if fmt == "Audio (MP3)" else item['quality']
                options = [fmt, qual]
                if item.get('sous_titres') and fmt != "Audio (MP3)":
                    options.append("ST")
                # Rend visible ce qui partira avec une session authentifiée.
                if item.get('cookies_mode') == COOKIES_TOUJOURS:
                    options.append("cookies")
                elif item.get('cookies_mode') == COOKIES_SECOURS:
                    options.append("cookies?")

                titre = item.get('titre')
                if titre is None:
                    libelle = f"{item['url']}  (analyse...)"
                elif item.get('playlist'):
                    libelle = f"[PLAYLIST · {item['nb_videos']} vidéos] {titre}"
                else:
                    libelle = titre

                self.queue_listbox.insert("end", f"{idx}. [{' | '.join(options)}] {libelle}\n")

        self.queue_listbox.configure(state="disabled")
        self.queue_listbox.see("end")

    def clear_queue(self):
        if self.is_downloading:
            messagebox.showwarning("Impossible", "Un téléchargement est en cours.")
            return
        self.download_queue = queue.Queue()
        self.update_queue_display()
        self.status_label.configure(text="File d'attente vidée.")
        self.progress_bar.set(0)

    # ------------------------------------------------------------------
    # Progression
    # ------------------------------------------------------------------
    def progress_hook(self, d):
        # Seul moyen d'interrompre yt-dlp en cours de téléchargement.
        if self.closing or self.stop_requested:
            raise ArretDemande()

        info = d.get('info_dict') or {}
        index = info.get('playlist_index')
        total_videos = info.get('n_entries') or info.get('playlist_count')
        prefixe = f"[{index}/{total_videos}] " if index and total_videos else ""

        if d['status'] == 'downloading':
            total = d.get('total_bytes') or d.get('total_bytes_estimate', 0)
            recu = d.get('downloaded_bytes', 0)
            if total:
                self.safe_ui_update(
                    self._update_progress_ui, recu / total,
                    format_speed(d.get('speed')), format_eta(d.get('eta')),
                    f"{prefixe}Téléchargement...")

        elif d['status'] == 'finished':
            self.safe_ui_update(self._update_progress_ui, 1.0, "N/A", "00:00",
                                f"{prefixe}Fusion des flux (remux)...")

    def _update_progress_ui(self, ratio, vitesse, eta, texte):
        self.progress_bar.set(ratio)
        self.status_label.configure(
            text=f"{texte} | {int(ratio * 100)}% | Vitesse : {vitesse} | Reste : {eta}")

    # ------------------------------------------------------------------
    # Traitement
    # ------------------------------------------------------------------
    def start_queue_processing(self):
        if self.download_queue.empty():
            messagebox.showinfo("Information", "La file d'attente est vide.")
            return
        if self.is_downloading:
            return

        self.is_downloading = True
        self.stop_requested = False
        # Le bouton de lancement devient le bouton d'arrêt : pas besoin
        # de fermer l'application pour interrompre.
        self.start_btn.configure(text="⏹ Arrêter", fg_color="#C0392B",
                                 hover_color="#E74C3C", command=self.request_stop)
        self.add_btn.configure(state="disabled")
        self.clear_btn.configure(state="disabled")

        threading.Thread(target=self.process_queue_thread, daemon=True).start()

    def request_stop(self):
        """Interrompt proprement : le hook de progression lève à la prochaine
        pulsation, et la boucle de file s'arrête sans vider ce qui reste."""
        self.stop_requested = True
        self.start_btn.configure(state="disabled", text="Arrêt en cours...")
        self.status_label.configure(text="Arrêt demandé...")
        log("arret demande par l'utilisateur")

    def process_queue_thread(self):
        """Enveloppe le traitement : si quoi que ce soit lève, l'UI est débloquée
        et l'erreur est affichée au lieu de laisser les boutons grisés."""
        self.had_errors = False
        self.error_details = []
        self.sous_titres_manquants = set()
        try:
            self._process_queue()
        except Exception as e:
            self.had_errors = True
            self.error_details.append(f"Erreur interne : {e}")
            log(f"ERREUR FATALE du thread : {e}\n{traceback.format_exc()}")
        finally:
            self.is_downloading = False
            self.safe_ui_update(self._reset_ui_after_download)

    def _construire_options(self, item, avec_cookies=False):
        """Options yt-dlp pour un élément de la file.

        AUCUN RÉENCODAGE VIDÉO : on sélectionne des flux déjà compatibles MP4
        et yt-dlp les fusionne avec -c copy. Seule l'extraction MP3 encode,
        par nature. L'intégration des sous-titres est un remux également.
        """
        fmt, qualite, dossier = item['format'], item['quality'], item['folder']

        if item.get('playlist'):
            # Une playlist part dans son propre sous-dossier, numérotée dans l'ordre.
            gabarit = os.path.join(dossier, '%(playlist_title)s',
                                   '%(playlist_index)03d - %(title)s.%(ext)s')
        else:
            gabarit = os.path.join(dossier, '%(title)s.%(ext)s')

        opts = {
            'outtmpl': gabarit,
            'progress_hooks': [self.progress_hook],
            'nocheckcertificate': True,
            'quiet': True,
            'no_warnings': True,
            'logger': YtDlpLogger(),
            # Tranches de 10 Mo au lieu d'un flux continu : sans ça YouTube
            # renvoie un HTTP 403 en cours de route sur les gros fichiers.
            'http_chunk_size': 10 * 1024 * 1024,
            'retries': 10,
            'fragment_retries': 10,
            'ignoreerrors': bool(item.get('playlist')),  # une vidéo morte ne tue pas la playlist
        }
        if self.ffmpeg_dir:
            opts['ffmpeg_location'] = self.ffmpeg_dir

        if avec_cookies:
            # Rattrapage uniquement. YouTube ne sert que quelques Mo à une requête
            # anonyme sur certaines vidéos (PO Token), puis renvoie un 403 : seule
            # une session authentifiée passe. Contrepartie : le téléchargement
            # devient rattachable au compte Google, d'où l'activation explicite.
            opts['cookiesfrombrowser'] = (NAVIGATEUR_COOKIES,)

        postprocesseurs = []

        if fmt == "Audio (MP3)":
            opts['format'] = 'bestaudio/best'
            postprocesseurs.append({
                'key': 'FFmpegExtractAudio',
                'preferredcodec': 'mp3',
                'preferredquality': '192',
            })
        else:
            vcodec = '[vcodec^=av01]' if fmt == "MP4 (AV1)" else '[vcodec^=avc1]'
            hauteur = '' if qualite == "Meilleure" else f'[height<={qualite.replace("p", "")}]'
            # Repli : codec voulu + audio AAC (100 % mp4 natif), puis codec
            # voulu + n'importe quel audio, puis sans contrainte de codec.
            opts['format'] = (
                f'bestvideo{vcodec}{hauteur}+bestaudio[acodec^=mp4a]/'
                f'bestvideo{vcodec}{hauteur}+bestaudio/'
                f'bestvideo{hauteur}+bestaudio/'
                f'best{hauteur}/best'
            )
            opts['merge_output_format'] = 'mp4'

            if item.get('sous_titres'):
                opts['writesubtitles'] = True
                opts['writeautomaticsub'] = True
                opts['subtitleslangs'] = LANGUES_SOUS_TITRES
                # Espace les requêtes : en rafale, YouTube répond 429.
                opts['sleep_interval_subtitles'] = 3
                # Intégration en mov_text : les pistes A/V restent copiées.
                postprocesseurs.append({'key': 'FFmpegEmbedSubtitle'})

        if postprocesseurs:
            opts['postprocessors'] = postprocesseurs
        return opts

    def _process_queue(self):
        while not self.download_queue.empty():
            if self.stop_requested or self.closing:
                break

            item = self.download_queue.get()
            self.safe_ui_update(self.update_queue_display)

            url = item['url']
            self.safe_ui_update(self.progress_bar.set, 0)
            self.safe_ui_update(self.status_label.configure,
                                text=f"Préparation : {(item.get('titre') or url)[:60]}...")

            log(f"--- Tache : {url} | {item['format']} | {item['quality']} "
                f"| ST={item.get('sous_titres')} | playlist={item.get('playlist')}")

            # Une URL frappée par un 403 est morte et ne peut pas être
            # rafraîchie en vol : on relance tout, ce qui ré-extrait des URLs
            # fraîches et reprend depuis le fichier .part.
            #
            # À partir de la 2e tentative, on bascule sur les cookies du
            # navigateur SI l'option est cochée : certaines vidéos exigent une
            # session authentifiée (PO Token) et ne servent que quelques Mo
            # sinon. Anonyme d'abord, identifié seulement en dernier recours.
            erreur = None
            mode_cookies = item.get('cookies_mode', COOKIES_JAMAIS)
            for essai in range(1, MAX_TENTATIVES + 1):
                if self.stop_requested or self.closing:
                    erreur = None
                    break

                if mode_cookies == COOKIES_TOUJOURS:
                    avec_cookies = True
                elif mode_cookies == COOKIES_SECOURS:
                    avec_cookies = essai > 1
                else:
                    avec_cookies = False

                opts = self._construire_options(item, avec_cookies=avec_cookies)
                if avec_cookies and essai == 2 and mode_cookies == COOKIES_SECOURS:
                    log(f"bascule sur les cookies {NAVIGATEUR_COOKIES} (session authentifiee)")
                    self.safe_ui_update(
                        self.status_label.configure,
                        text=f"403 persistant — nouvelle tentative avec les "
                             f"cookies {NAVIGATEUR_COOKIES}...")

                try:
                    with YoutubeDLSousTitresFacultatifs(
                            opts, self.sous_titres_manquants) as ydl:
                        ydl.download([url])
                    erreur = None
                    break
                except ArretDemande:
                    erreur = None
                    break
                except yt_dlp.utils.DownloadError as e:
                    # L'arrêt utilisateur remonte parfois enveloppé par yt-dlp.
                    if self.stop_requested or self.closing or "ArretDemande" in str(e):
                        erreur = None
                        break
                    erreur = f"{e}"
                    log(f"tentative {essai}/{MAX_TENTATIVES} echouee "
                        f"(cookies={avec_cookies}) : {e}")
                    if essai < MAX_TENTATIVES:
                        self.safe_ui_update(
                            self.status_label.configure,
                            text=f"Interrompu, reprise {essai + 1}/{MAX_TENTATIVES}...")
                        time.sleep(3)
                except Exception as e:
                    erreur = f"{type(e).__name__} : {e}"
                    log(f"ERREUR INATTENDUE {url}\n{traceback.format_exc()}")
                    break

            if erreur and not (self.stop_requested or self.closing):
                self.had_errors = True
                self.error_details.append(
                    f"{url}\n   → après {MAX_TENTATIVES} tentatives : {erreur}")

            self.download_queue.task_done()

    def _reset_ui_after_download(self):
        self.start_btn.configure(state="normal", text="▶ Lancer la file d'attente",
                                 fg_color=["#3B8ED0", "#1F6AA5"], hover_color=["#36719F", "#144870"],
                                 command=self.start_queue_processing)
        self.add_btn.configure(state="normal")
        self.clear_btn.configure(state="normal")
        self.update_queue_display()

        if self.stop_requested:
            self.progress_bar.set(0)
            restants = self.download_queue.qsize()
            self.status_label.configure(
                text=f"⏹ Arrêté. {restants} élément(s) encore en file.")
            self.stop_requested = False
            return

        self.progress_bar.set(1.0)

        note = ""
        if self.sous_titres_manquants:
            liste = "\n".join(sorted(self.sous_titres_manquants)[:10])
            note = f"\n\nSous-titres non récupérés :\n{liste}"

        if self.had_errors:
            self.status_label.configure(text="⚠ Terminé, mais au moins un élément a échoué.")
            detail = "\n\n".join(self.error_details) or "Aucun détail disponible."
            if len(detail) > 1200:
                detail = detail[:1200] + "\n[...] (suite dans le journal)"
            messagebox.showwarning(
                "Terminé avec erreurs",
                f"Au moins un téléchargement a échoué.\n\n{detail}{note}\n\n"
                f"Journal complet :\n{LOG_FILE}")
        else:
            self.status_label.configure(text="✅ Tous les téléchargements sont terminés !")
            messagebox.showinfo(
                "Succès", f"Toute la file d'attente a été traitée avec succès !{note}")


if __name__ == "__main__":
    app = YtDlpApp()
    app.mainloop()
