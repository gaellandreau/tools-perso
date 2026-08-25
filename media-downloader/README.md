# Media Downloader

*🇬🇧 English · [🇫🇷 Français](README.fr.md)*

A small Windows GUI for [yt-dlp](https://github.com/yt-dlp/yt-dlp), built on one
principle:

> **It is a ripper. It never re-encodes.**

It downloads the streams as the source serves them and only puts them back into
an MP4 container. Every design decision follows from that.

> **Note:** the interface itself is in French. The code and both READMEs are
> documented in English and French. Renaming the UI strings is a
> search-and-replace away if you need it.

---

## Why "never re-encode"

Re-encoding a stream that is already compressed does two kinds of damage at
once: it **loses quality**, and it **burns CPU time** to produce something worse
than the original.

A real case from development: a 16-minute 1440p video, already encoded in AV1,
was being re-encoded *to AV1* — purely to change the container from `.webm` to
`.mp4`. That cost about 25 minutes of CPU and a visibly degraded image.

Remuxing the same file took **one second**, with no loss whatsoever.

So the app selects streams that are already MP4-compatible and lets yt-dlp merge
them with `-c copy`. There is no `FFmpegVideoConvertor` anywhere in the pipeline.

**H.265 is deliberately absent** from the format list: YouTube never serves it,
so producing it would require re-encoding — which contradicts the whole point.

---

## Requirements

### FFmpeg — required

Needed to merge the video and audio streams. Install it however you like; the
app finds it by walking up from its own location, then falls back to `PATH`:

```
winget install --id Gyan.FFmpeg
```

Keep `ffprobe.exe` alongside it — yt-dlp genuinely uses it to inspect streams.

### Deno — strongly recommended

```
winget install --id DenoLand.Deno --exact
```

YouTube protects its stream URLs with deliberately unreadable JavaScript that
computes a signature. Getting a valid URL means **executing that code**. A
browser does it natively — which is exactly why a browser extension never hits
this problem. yt-dlp is Python: without a JS engine it falls back to alternate
API clients whose URLs break mid-download with **HTTP 403**.

**Deno alone is not enough.** It is the *engine*; it also needs the EJS solver
*script*, which ships as the `yt-dlp-ejs` package (already in
`requirements.txt`). Without it the log shows `n challenge solving failed` and
403s persist even with Deno installed.

The app locates Deno directly at its install path, so no session restart is
needed. The path it found is written to the log at startup.

### Python 3.10+ — only to run from source or build the .exe

The compiled executable needs nothing else.

---

## Running it

From source:

```
python -m venv venv
venv\Scripts\python.exe -m pip install -r requirements.txt
venv\Scripts\python.exe app.py
```

Or build a standalone executable — see [Building](#building-the-executable).

---

## Using it

1. Paste a URL (pressing **Enter** adds it straight to the queue)
2. Pick format, quality, and subtitles if you want them
3. **+ Ajouter à la file** — you can stack several
4. **▶ Lancer la file d'attente** — the button becomes **⏹ Arrêter** while running

### Formats

| Choice | What you get | Re-encoded? |
|---|---|---|
| **MP4 (H.264)** | h264 + AAC — plays everywhere | no, remux |
| **MP4 (AV1)** | the AV1 stream as-is, in MP4 | no, remux |
| **Audio (MP3)** | MP3 192 kbps | yes — inherent to audio extraction |

**H.264 tops out at 1080p on YouTube.** For 1440p and above you need AV1: it is
the only codec YouTube serves at those resolutions.

The AV1 option does not *create* AV1 — it selects the AV1 stream YouTube already
publishes. Smaller file at equal quality, less universal playback on old
hardware.

### Stopping

**⏹ Arrêter** interrupts the current download **without closing the app** and
**without clearing the queue**. What is left stays queued; restarting resumes
from the `.part` files.

Closing the window cuts everything, including any child `ffmpeg` process. No
orphan keeps running in the background.

### Playlists

A playlist URL is detected automatically when added. The queue shows
`[PLAYLIST · N vidéos]` with its title, and progress reads `[3/19]` while
running.

Contents go into a **subfolder named after the playlist**, numbered in order
(`001 - Title.mp4`). A deleted or private video does not stop the rest.

### Subtitles

The checkbox fetches `fr` and `en` tracks (including auto-generated ones) and
**embeds them into the MP4** as `mov_text`.

This does not re-encode the video: adding a subtitle track is a remux, audio and
video streams stay copied. Change the languages via `LANGUES_SOUS_TITRES` at the
top of `app.py`.

---

## Browser cookies — read this before enabling

Some videos require an **authenticated session** (YouTube's PO Token): the
server hands out a few megabytes to an anonymous request, then returns HTTP 403.
Measured on one test video: 403 after 19.5 MB anonymously, 775 MB complete with
cookies.

The app can borrow your browser's cookies to get past this. **Three modes:**

| Mode | Behaviour | Use when |
|---|---|---|
| **Jamais (anonyme)** | never uses cookies | default — most videos |
| **En secours (après un 403)** | 1st attempt anonymous, cookies from the 2nd | you don't know in advance |
| **Toujours (aucun essai perdu)** | cookies from the 1st attempt | you know the video needs it |

### What this actually does

**Nothing is stored, copied, or configured by you.** The app does not hold a
cookie, a token, or a password anywhere — not in the code, not in `config.json`,
not in the log. When a download runs in a cookie-enabled mode, yt-dlp reads your
browser's own cookie database **live, on your machine**, and uses it for that
request only.

So there is no setup step. Just be logged into YouTube in the browser, in the
same OS user account.

### What it costs you

**The download stops being anonymous.** It is performed with your Google
session, and YouTube can tie it to your account. That is the price for those
specific videos — it should not be paid on all of them, which is why the default
is *Jamais* and why the first attempt in *En secours* mode is always anonymous.

The queue marks affected entries (`cookies` or `cookies?`) so you can see what
will go out authenticated, and the log records every switch.

### Changing the browser

Firefox by default. Edit one line at the top of `app.py`:

```python
NAVIGATEUR_COOKIES = "firefox"   # chrome, chromium, edge, brave, opera, vivaldi, safari, whale
```

If the browser locks its cookie database, close it and retry.

---

## Updating yt-dlp — one button, no rebuild

yt-dlp changes often, because YouTube changes often. A frozen copy inside an
executable would eventually stop working, with an error message that points
nowhere near the real cause.

At startup the app checks PyPI in a background thread and compares. If a newer
version exists, the line under the title turns orange and the button offers the
update. One click downloads it; **it becomes active on the next launch.**

That delay is deliberate: the running process already has the old module in
memory, so swapping it live would do nothing and could break a download in
progress.

### How it works

yt-dlp is bundled in the executable *and* placed next to it in `ytdlp\`. The
external copy wins, because its folder is inserted at the front of `sys.path`
**before** `import yt_dlp`, at the top of `app.py`.

Two properties make this simple: the yt-dlp wheel is `py3-none-any` — pure
Python, just a zip of `.py` files, nothing to compile — and no optional
dependency is installed here, so yt-dlp runs on the standard library alone. The
external folder only ever needs the `yt_dlp` package.

**Keep the bundled copy.** Building with `--exclude-module yt_dlp` to slim the
executable looks tempting and fails: PyInstaller then never sees yt-dlp's own
imports, so standard-library modules only it needs are left out, and the
external copy dies on `ModuleNotFoundError: No module named 'getpass'` — silently,
because a `--windowed` build has no console. Keeping the analysis also gives you
a **fallback**: delete `ytdlp\` and the app still runs on the frozen copy.

---

## Troubleshooting

Everything goes to `media_downloader.log`, next to the executable. A `--windowed`
build has no console, so this is the only way to see what happened. Failures are
also shown in the window, with the real error text.

The startup line reports the three things that matter:

```
demarrage | yt-dlp=2026.08.19 depuis ...\ytdlp\yt_dlp | ffmpeg=... | deno=...
```

If `deno=ABSENT`, expect 403s on large files.

### HTTP 403 Forbidden

Two distinct causes — worth diagnosing separately.

**A — the JavaScript challenge is not being solved.** Deno provides the engine,
`yt-dlp-ejs` provides the script to run on it. You need both. Signature in the
log: `n challenge solving failed`.

**B — no PO Token.** YouTube serves a few megabytes anonymously then cuts. The
tell is a *constant* ceiling regardless of codec or chunk size; genuine
throttling breaks at variable points. Fix: enable cookies (above).

Beyond that, the app already downloads in 10 MB chunks (`http_chunk_size`) and
retries up to four times, resuming from the `.part` file. A URL hit by a 403 is
dead and cannot be refreshed in flight, which is why it restarts the whole
download rather than retrying the HTTP request.

---

## Building the executable

```
venv\Scripts\python.exe -m PyInstaller --noconfirm --onefile --windowed ^
  --name MediaDownloaderGUI --icon Icon.ico ^
  --collect-all customtkinter --collect-all yt_dlp_ejs app.py
```

`--collect-all customtkinter` is **required**: the library loads its themes from
`.json` files that PyInstaller's static analysis misses. Without it the build
succeeds and the app crashes at launch.

Do not add `--exclude-module yt_dlp` — see above for why.

After building, copy the `yt_dlp` package next to the executable as
`ytdlp\yt_dlp\`, or just click the update button once and restart.

### Regenerating the icon

```
venv\Scripts\python.exe make_icon.py
```

Renders a white **D** on a blue badge using **Archivo Black** (Google Fonts, SIL
Open Font License). The badge is not decorative: a dark glyph on a transparent
background is invisible on a dark taskbar.

---

## Licenses

[MIT](../LICENSE) © Gaël Landreau

| Component | License |
|---|---|
| yt-dlp | Unlicense |
| yt-dlp-ejs | Unlicense / MIT / ISC |
| CustomTkinter | CC0 |
| psutil | BSD-3-Clause |
| Pillow | MIT-CMU |
| Archivo Black (icon) | SIL Open Font License |

All permissive, so MIT applies cleanly.

**FFmpeg is not distributed here.** The common "full" builds are compiled with
`--enable-gpl --enable-version3`, which makes them **GPL v3**. Installing it
yourself keeps this repository free of that obligation — and if you ever ship a
binary release bundling `ffmpeg.exe`, you take on GPL v3 compliance.

---

## Known limitations

- **Windows only** — the Deno lookup and process handling are Windows-specific.
- **French interface.**
- Progress is per-stream, not per-queue: it restarts between video and audio.
  The `[3/19]` counter does track position within a playlist.
- No audio-track selection (language, quality) — yt-dlp takes the best available.
- The queue is not saved between sessions; `.part` files are reused, the list is not.
- Stopping waits for the next progress callback — a fraction of a second in practice.

### When not to use it

For a one-off YouTube video, **a browser extension is more direct**: it lives
inside the browser, inherits the session, and knows neither the JS-engine problem
nor the 403s. This tool earns its place on whole playlists, batch downloads,
other sites, and scripted use.
