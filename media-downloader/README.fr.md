# Media Downloader

*[🇬🇧 English](README.md) · 🇫🇷 Français*

Une petite interface Windows pour [yt-dlp](https://github.com/yt-dlp/yt-dlp),
construite sur un seul principe :

> **C'est un ripper. Il ne réencode jamais.**

Il récupère les flux tels que la source les diffuse et se contente de les
remettre dans un conteneur MP4. Toute la conception en découle.

---

## Pourquoi « jamais de réencodage »

Réencoder un flux déjà compressé fait deux dégâts d'un coup : il **perd de la
qualité** et **brûle du temps CPU** pour produire un résultat inférieur à
l'original.

Cas réel rencontré pendant le développement : une vidéo de 16 min en 1440p, déjà
encodée en AV1, était réencodée *en AV1* — uniquement pour faire passer le
conteneur de `.webm` à `.mp4`. Coût : environ 25 minutes de CPU et une image
visiblement dégradée.

Le remux du même fichier a pris **une seconde**, sans aucune perte.

L'appli sélectionne donc des flux déjà compatibles MP4 et laisse yt-dlp les
fusionner avec `-c copy`. Aucun `FFmpegVideoConvertor` nulle part dans la chaîne.

**H.265 est délibérément absent** de la liste des formats : YouTube n'en diffuse
jamais, en produire imposerait un réencodage — ce qui contredit tout le principe.

---

## Prérequis

### FFmpeg — obligatoire

Nécessaire pour fusionner les flux vidéo et audio. Installez-le comme vous
voulez ; l'appli le cherche en remontant depuis son propre emplacement, puis se
rabat sur le `PATH` :

```
winget install --id Gyan.FFmpeg
```

Gardez `ffprobe.exe` à côté : yt-dlp s'en sert réellement pour analyser les flux.

### Deno — fortement recommandé

```
winget install --id DenoLand.Deno --exact
```

YouTube protège ses URLs de flux avec du JavaScript délibérément illisible qui
calcule une signature. Obtenir une URL valide suppose d'**exécuter ce code**. Un
navigateur le fait nativement — c'est exactement pour ça qu'une extension de
navigateur ne rencontre jamais ce problème. yt-dlp est en Python : sans moteur
JS, il se rabat sur des clients d'API détournés dont les URLs cassent en cours
de téléchargement avec un **HTTP 403**.

**Deno seul ne suffit pas.** Il est le *moteur* ; il lui faut aussi le *script*
résolveur EJS, fourni par le paquet `yt-dlp-ejs` (déjà dans
`requirements.txt`). Sans lui, le journal affiche `n challenge solving failed`
et les 403 persistent malgré Deno installé.

L'appli localise Deno directement à son emplacement d'installation : aucun
redémarrage de session nécessaire. Le chemin trouvé est écrit dans le journal au
démarrage.

### Python 3.10+ — uniquement pour lancer depuis les sources ou compiler

L'exécutable compilé n'a besoin de rien d'autre.

---

## Lancement

Depuis les sources :

```
python -m venv venv
venv\Scripts\python.exe -m pip install -r requirements.txt
venv\Scripts\python.exe app.py
```

Ou compilez un exécutable autonome — voir [Compilation](#compiler-lexécutable).

---

## Utilisation

1. Collez une URL (la touche **Entrée** l'ajoute directement à la file)
2. Choisissez format, qualité, et sous-titres si besoin
3. **+ Ajouter à la file** — on peut en empiler plusieurs
4. **▶ Lancer la file d'attente** — le bouton devient **⏹ Arrêter** pendant le traitement

### Les formats

| Choix | Ce que vous obtenez | Réencodage ? |
|---|---|---|
| **MP4 (H.264)** | h264 + AAC — lisible partout | non, remux |
| **MP4 (AV1)** | le flux AV1 tel quel, en MP4 | non, remux |
| **Audio (MP3)** | MP3 192 kbps | oui — inhérent à l'extraction audio |

**H.264 plafonne à 1080p sur YouTube.** Pour du 1440p et au-delà, il faut passer
par AV1 : c'est le seul codec dans lequel YouTube diffuse ces résolutions.

L'option AV1 ne *fabrique* pas de l'AV1 — elle sélectionne le flux AV1 que
YouTube publie déjà. Fichier plus léger à qualité égale, lecture moins
universelle sur vieux matériel.

### Arrêter

**⏹ Arrêter** interrompt le téléchargement en cours **sans fermer
l'application** et **sans vider la file**. Ce qui reste est conservé ; relancer
reprend depuis les fichiers `.part`.

Fermer la fenêtre coupe tout, y compris les processus `ffmpeg` enfants. Aucun
orphelin ne continue en arrière-plan.

### Playlists

Une URL de playlist est détectée automatiquement à l'ajout. La file affiche
`[PLAYLIST · N vidéos]` avec son titre, et la progression indique `[3/19]`
pendant le traitement.

Le contenu part dans un **sous-dossier au nom de la playlist**, numéroté dans
l'ordre (`001 - Titre.mp4`). Une vidéo supprimée ou privée n'interrompt pas le
reste.

### Sous-titres

La case récupère les pistes `fr` et `en` (y compris auto-générées) et les
**intègre au MP4** en `mov_text`.

Ça ne réencode pas la vidéo : ajouter une piste de sous-titres est un remux, les
flux audio et vidéo restent copiés. Changez les langues via
`LANGUES_SOUS_TITRES`, en haut de `app.py`.

---

## Cookies du navigateur — à lire avant d'activer

Certaines vidéos exigent une **session authentifiée** (le PO Token de YouTube) :
le serveur sert quelques mégaoctets à une requête anonyme, puis renvoie un HTTP
403. Mesuré sur une vidéo de test : 403 après 19,5 Mo en anonyme, 775 Mo complets
avec les cookies.

L'appli peut emprunter les cookies de votre navigateur pour passer cet obstacle.
**Trois modes :**

| Mode | Comportement | Quand l'utiliser |
|---|---|---|
| **Jamais (anonyme)** | n'utilise jamais les cookies | défaut — la majorité des vidéos |
| **En secours (après un 403)** | 1ʳᵉ tentative anonyme, cookies dès la 2ᵉ | vous ne savez pas à l'avance |
| **Toujours (aucun essai perdu)** | cookies dès la 1ʳᵉ tentative | vous savez que la vidéo l'exige |

### Ce que ça fait réellement

**Rien n'est stocké, copié, ni à configurer de votre part.** L'appli ne détient
aucun cookie, aucun jeton, aucun mot de passe — ni dans le code, ni dans
`config.json`, ni dans le journal. Quand un téléchargement s'exécute dans un mode
avec cookies, yt-dlp lit la base de cookies de votre navigateur **en direct, sur
votre machine**, et s'en sert pour cette requête uniquement.

Il n'y a donc aucune étape d'installation. Soyez simplement connecté à YouTube
dans le navigateur, sous la même session Windows.

### Ce que ça coûte

**Le téléchargement cesse d'être anonyme.** Il est effectué avec votre session
Google, et YouTube peut le rattacher à votre compte. C'est le prix pour ces
vidéos-là — il ne doit pas être payé sur toutes, d'où le défaut sur *Jamais* et
la première tentative toujours anonyme en mode *En secours*.

La file marque les entrées concernées (`cookies` ou `cookies?`) pour rendre
visible ce qui partira authentifié, et le journal trace chaque bascule.

### Changer de navigateur

Firefox par défaut. Une seule ligne à modifier en haut de `app.py` :

```python
NAVIGATEUR_COOKIES = "firefox"   # chrome, chromium, edge, brave, opera, vivaldi, safari, whale
```

Si le navigateur verrouille sa base de cookies, fermez-le et réessayez.

---

## Mettre à jour yt-dlp — un bouton, sans recompiler

yt-dlp change souvent, parce que YouTube change souvent. Une copie figée dans un
exécutable finirait par cesser de fonctionner, avec un message d'erreur qui ne
pointerait pas du tout vers la vraie cause.

Au démarrage, l'appli interroge PyPI dans un thread séparé et compare. Si une
version plus récente existe, la ligne sous le titre passe en orange et le bouton
propose la mise à jour. Un clic la télécharge ; **elle devient active au
lancement suivant.**

Ce délai est délibéré : le processus en cours a déjà l'ancien module en mémoire,
le remplacer à chaud n'aurait aucun effet et risquerait de casser un
téléchargement.

### Comment ça marche

yt-dlp est embarqué dans l'exécutable *et* posé à côté dans `ytdlp\`. La copie
externe gagne, parce que son dossier est inséré en tête de `sys.path` **avant**
le `import yt_dlp`, en haut de `app.py`.

Deux propriétés rendent l'opération simple : la roue yt-dlp est `py3-none-any` —
du Python pur, un simple zip de `.py`, rien à compiler — et aucune dépendance
optionnelle n'est installée ici, donc yt-dlp tourne sur la seule bibliothèque
standard. Le dossier externe n'a jamais à contenir que le paquet `yt_dlp`.

**Gardez la copie embarquée.** Compiler avec `--exclude-module yt_dlp` pour
alléger l'exécutable est tentant et échoue : PyInstaller ne voit alors plus les
imports de yt-dlp, les modules standard dont lui seul a besoin sont laissés de
côté, et la copie externe meurt sur `ModuleNotFoundError: No module named
'getpass'` — en silence, un build `--windowed` n'ayant pas de console. Garder
l'analyse offre en prime un **filet** : supprimez `ytdlp\` et l'appli tourne
encore sur la copie figée.

---

## Dépannage

Tout part dans `media_downloader.log`, à côté de l'exécutable. Un build
`--windowed` n'a pas de console : c'est le seul moyen de voir ce qui s'est passé.
Les échecs sont aussi affichés dans la fenêtre, avec le texte réel de l'erreur.

La ligne de démarrage indique les trois éléments qui comptent :

```
demarrage | yt-dlp=2026.08.19 depuis ...\ytdlp\yt_dlp | ffmpeg=... | deno=...
```

Si `deno=ABSENT`, attendez-vous à des 403 sur les gros fichiers.

### HTTP 403 Forbidden

Deux causes distinctes — à diagnostiquer séparément.

**A — le défi JavaScript n'est pas résolu.** Deno fournit le moteur,
`yt-dlp-ejs` fournit le script à exécuter dessus. Il faut les deux. Signature
dans le journal : `n challenge solving failed`.

**B — pas de PO Token.** YouTube sert quelques mégaoctets en anonyme puis coupe.
L'indice est un plafond *constant*, quel que soit le codec ou la taille des
tranches ; un vrai throttling casse à des endroits variables. Correction :
activer les cookies (ci-dessus).

Au-delà, l'appli télécharge déjà par tranches de 10 Mo (`http_chunk_size`) et
réessaie jusqu'à quatre fois en reprenant depuis le `.part`. Une URL frappée par
un 403 est morte et ne peut pas être rafraîchie en vol : c'est pourquoi elle
relance le téléchargement complet plutôt que la requête HTTP.

---

## Compiler l'exécutable

```
venv\Scripts\python.exe -m PyInstaller --noconfirm --onefile --windowed ^
  --name MediaDownloaderGUI --icon Icon.ico ^
  --collect-all customtkinter --collect-all yt_dlp_ejs app.py
```

`--collect-all customtkinter` est **indispensable** : la bibliothèque charge ses
thèmes depuis des fichiers `.json` que l'analyse statique de PyInstaller ne
détecte pas. Sans lui, la compilation réussit et l'appli plante au lancement.

N'ajoutez pas `--exclude-module yt_dlp` — voir plus haut.

Après compilation, copiez le paquet `yt_dlp` à côté de l'exécutable dans
`ytdlp\yt_dlp\`, ou cliquez simplement une fois sur le bouton de mise à jour puis
redémarrez.

### Régénérer l'icône

```
venv\Scripts\python.exe make_icon.py
```

Rend un **D** blanc sur pastille bleue avec **Archivo Black** (Google Fonts,
licence SIL Open Font). La pastille n'est pas décorative : un glyphe sombre sur
fond transparent est invisible sur une barre des tâches sombre.

---

## Licences

[MIT](../LICENSE) © Gaël Landreau

| Composant | Licence |
|---|---|
| yt-dlp | Unlicense |
| yt-dlp-ejs | Unlicense / MIT / ISC |
| CustomTkinter | CC0 |
| psutil | BSD-3-Clause |
| Pillow | MIT-CMU |
| Archivo Black (icône) | SIL Open Font License |

Toutes permissives : la licence MIT s'applique sans réserve.

**FFmpeg n'est pas distribué ici.** Les builds « full » courants sont compilés
avec `--enable-gpl --enable-version3`, ce qui les place sous **GPL v3**.
L'installer soi-même garde ce dépôt libre de cette obligation — et si vous
publiez un jour une release binaire embarquant `ffmpeg.exe`, vous assumez la
conformité GPL v3.

---

## Limites connues

- **Windows uniquement** — la localisation de Deno et la gestion des processus sont spécifiques à Windows.
- **Interface en français.**
- La progression est par flux, pas par file : elle repart entre la vidéo et l'audio. Le compteur `[3/19]` situe en revanche correctement dans une playlist.
- Pas de choix de piste audio (langue, qualité) — yt-dlp prend la meilleure disponible.
- La file n'est pas sauvegardée entre deux sessions ; les `.part` sont réutilisés, la liste non.
- L'arrêt attend la pulsation suivante du hook de progression — une fraction de seconde en pratique.

### Quand ne pas l'utiliser

Pour une vidéo YouTube ponctuelle, **une extension de navigateur est plus
directe** : elle vit dans le navigateur, hérite de la session, et ne connaît ni
le problème du moteur JS ni les 403. Cet outil prend l'avantage sur les playlists
entières, les téléchargements en lot, les autres sites et l'usage scripté.
