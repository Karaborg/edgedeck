#!/usr/bin/env python3
"""Build the website into a folder: each language's pages (en/, tr/, ...) in layout.html, and the browser demo in demo/.

  python3 website/build.py site
  python3 -m http.server 8790 -d site"""
import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SITE = "https://edgedeck.karaborg.com"
HOME = {"en": "/", "tr": "/tr/", "de": "/de/", "fr": "/fr/", "es": "/es/", "ru": "/ru/"}
# {language: (its own name, its flag, 30 x 20)}
LANGUAGES = {
    "en": ("English", '<path fill="#012169" d="M0 0h30v20H0z"/><path stroke="#fff" stroke-width="4" d="m0 0 30 20M30 0 0 20"/><path stroke="#c8102e" stroke-width="1.5" d="m0 0 30 20M30 0 0 20"/><path stroke="#fff" stroke-width="6.6" d="M15 0v20M0 10h30"/><path stroke="#c8102e" stroke-width="4" d="M15 0v20M0 10h30"/>'),
    "tr": ("Türkçe", '<path fill="#e30a17" d="M0 0h30v20H0z"/><circle cx="10" cy="10" r="5" fill="#fff"/><circle cx="11.25" cy="10" r="4" fill="#e30a17"/><path fill="#fff" d="m13.9 10 4.5-1.5-2.8 3.9V7.6l2.8 3.9z"/>'),
    "de": ("Deutsch", '<path d="M0 0h30v7H0z"/><path fill="#d00" d="M0 6.67h30v7H0z"/><path fill="#ffce00" d="M0 13.33h30V20H0z"/>'),
    "fr": ("Français", '<path fill="#fff" d="M0 0h30v20H0z"/><path fill="#000091" d="M0 0h10v20H0z"/><path fill="#e1000f" d="M20 0h10v20H20z"/>'),
    "es": ("Español", '<path fill="#aa151b" d="M0 0h30v20H0z"/><path fill="#f1bf00" d="M0 5h30v10H0z"/>'),
    "ru": ("Русский", '<path fill="#fff" d="M0 0h30v7H0z"/><path fill="#0039a6" d="M0 6.67h30v7H0z"/><path fill="#d52b1e" d="M0 13.33h30V20H0z"/>'),
}
PAGES = {  # page: {language: (title, description)}
    "index": {
        "en": ("EdgeDeck: a control panel for your second screen on Linux",
               "EdgeDeck turns a touch screen or spare monitor into a control panel for your Linux desktop: system stats, media, app buttons and 23 plugins. Free and open source."),
        "tr": ("EdgeDeck: ikinci ekranın için Linux kontrol paneli",
               "EdgeDeck, dokunmatik ekranını ya da boştaki monitörünü Linux bilgisayarının kontrol paneli yapar: sıcaklıklar, müzik, uygulamalar ve 23 eklenti. Ücretsiz ve açık kaynak."),
        "de": ("EdgeDeck: ein Bedienfeld für deinen Zweitbildschirm unter Linux",
               "EdgeDeck macht aus einem Touchscreen oder freien Monitor ein Bedienfeld für deinen Linux-Desktop: Systemwerte, Medien, App-Tasten und 23 Plugins. Kostenlos und Open Source."),
        "fr": ("EdgeDeck : un panneau de contrôle pour votre deuxième écran sous Linux",
               "EdgeDeck transforme un écran tactile ou un moniteur inutilisé en panneau de contrôle pour votre bureau Linux : infos système, musique, applications et 23 plugins. Gratuit et open source."),
        "es": ("EdgeDeck: un panel de control para tu segunda pantalla en Linux",
               "EdgeDeck convierte una pantalla táctil o un monitor que no usas en un panel de control para tu escritorio Linux: datos del sistema, música, aplicaciones y 23 plugins. Gratis y de código abierto."),
        "ru": ("EdgeDeck: панель управления для второго экрана в Linux",
               "EdgeDeck превращает сенсорный экран или свободный монитор в панель управления для рабочего стола Linux: данные о системе, музыка, приложения и 23 плагина. Бесплатно, с открытым кодом.")},
    "plugins": {
        "en": ("EdgeDeck plugins: Spotify, Steam, OBS, Macros and 19 more",
               "All 23 EdgeDeck plugins with pictures, what each one does and what it needs."),
        "tr": ("EdgeDeck eklentileri: Spotify, Steam, OBS, Makrolar ve 19 tane daha",
               "23 EdgeDeck eklentisinin hepsi: görüntüleri, ne yaptıkları ve neye ihtiyaç duydukları."),
        "de": ("EdgeDeck-Plugins: Spotify, Steam, OBS, Makros und 19 weitere",
               "Alle 23 EdgeDeck-Plugins mit Bildern, was jedes kann und was es braucht."),
        "fr": ("Plugins EdgeDeck : Spotify, Steam, OBS, Macros et 19 autres",
               "Les 23 plugins d'EdgeDeck en images : ce que fait chacun et ce qu'il lui faut."),
        "es": ("Plugins de EdgeDeck: Spotify, Steam, OBS, Macros y 19 más",
               "Los 23 plugins de EdgeDeck con imágenes, qué hace cada uno y qué necesita."),
        "ru": ("Плагины EdgeDeck: Spotify, Steam, OBS, Макросы и ещё 19",
               "Все 23 плагина EdgeDeck с картинками: что делает каждый и что ему нужно.")},
    "security": {
        "en": ("EdgeDeck security: what it can reach and what leaves your computer",
               "What EdgeDeck can do on your computer, who can talk to it, which services it contacts and where passwords are kept."),
        "tr": ("EdgeDeck güvenlik: nelere erişir, bilgisayarından ne çıkar",
               "EdgeDeck bilgisayarında neler yapabilir, ona kim ulaşabilir, hangi servislere bağlanır ve şifreler nerede durur."),
        "de": ("EdgeDeck-Sicherheit: worauf es zugreift und was deinen Computer verlässt",
               "Was EdgeDeck auf deinem Computer tun kann, wer mit ihm sprechen kann, welche Dienste es kontaktiert und wo Passwörter liegen."),
        "fr": ("Sécurité d'EdgeDeck : à quoi il accède et ce qui sort de votre ordinateur",
               "Ce qu'EdgeDeck peut faire sur votre ordinateur, qui peut lui parler, quels services il contacte et où sont gardés les mots de passe."),
        "es": ("Seguridad de EdgeDeck: a qué accede y qué sale de tu ordenador",
               "Qué puede hacer EdgeDeck en tu ordenador, quién puede hablar con él, con qué servicios se conecta y dónde se guardan las contraseñas."),
        "ru": ("Безопасность EdgeDeck: к чему есть доступ и что покидает компьютер",
               "Что EdgeDeck может делать на вашем компьютере, кто может к нему обратиться, с какими сервисами он связывается и где хранятся пароли.")},
}
TEXT = {
    "en": {"skip": "Skip to content", "nav": "Main", "plugins": "Plugins", "security": "Security", "install": "Install", "language": "Language", "dark": "Dark theme",
           "about": "EdgeDeck is a community project. It isn't made by or affiliated with Corsair. Most of its code is written with Claude Code and tested on real hardware by its maintainer.",
           "source": "Source code", "settings": "Settings guide", "report": "Report a problem",
           "poster": "The EdgeDeck panel: clock, weather and app buttons on the left, CPU, GPU and memory in the middle, music and quick actions on the right",
           "frame": "EdgeDeck running in your browser with sample data",
           "caption": 'This is the real panel, running here with sample data. <span class="big">Try it, or pick</span><span class="small">Pick</span> a plugin to open it.',
           "back": "Back to the main view", "full": "Open the demo full screen", "theme": "Theme", "all": "All 23 plugins",
           "copy": "Copy these commands", "copied": "Copied", "nocopy": "Couldn't copy. The commands are selected, press Ctrl+C",
           "scene": "A desk to scale: a game on a 27-inch monitor, and EdgeDeck on the long, low screen under it", "needs": "Needs:", "try": "Try it on the panel",
           "scene_note": "A 27-inch monitor and a Xeneon Edge, to scale"},
    "tr": {"skip": "İçeriğe geç", "nav": "Ana menü", "plugins": "Eklentiler", "security": "Güvenlik", "install": "Kurulum", "language": "Dil", "dark": "Koyu tema",
           "about": "EdgeDeck bir topluluk projesidir. Corsair tarafından yapılmadı, Corsair'le bir bağı yok. Kodunun çoğu Claude Code ile yazıldı, geliştiricisi gerçek donanımda deniyor.",
           "source": "Kaynak kod", "settings": "Ayar rehberi (İngilizce)", "report": "Sorun bildir",
           "poster": "EdgeDeck paneli: solda saat, hava durumu ve uygulamalar, ortada işlemci, ekran kartı ve bellek, sağda müzik ve hızlı düğmeler",
           "frame": "Örnek verilerle tarayıcında çalışan EdgeDeck",
           "caption": 'Bu gerçek panel, burada örnek verilerle çalışıyor. <span class="big">Kurcala ya da açmak için bir eklenti seç.</span><span class="small">Açmak için bir eklenti seç.</span>',
           "back": "Ana görünüme dön", "full": "Demoyu tam ekran aç", "theme": "Tema", "all": "Tüm eklentiler",
           "copy": "Komutları kopyala", "copied": "Kopyalandı", "nocopy": "Kopyalanamadı. Komutlar seçili, Ctrl+C'ye bas",
           "scene": "Ölçekli bir masa: 27 inç monitörde oyun, altındaki uzun ve alçak ekranda EdgeDeck", "needs": "Gereken:", "try": "Panelde dene",
           "scene_note": "27 inç monitör ve Xeneon Edge, gerçek oranlarıyla"},
    "de": {"skip": "Zum Inhalt springen", "nav": "Hauptmenü", "plugins": "Plugins", "security": "Sicherheit", "install": "Installation", "language": "Sprache", "dark": "Dunkles Design",
           "about": "EdgeDeck ist ein Community-Projekt. Es stammt nicht von Corsair und steht in keiner Verbindung zu Corsair. Der Großteil des Codes ist mit Claude Code geschrieben und wird vom Entwickler auf echter Hardware getestet.",
           "source": "Quellcode", "settings": "Anleitung zu den Einstellungen (Englisch)", "report": "Problem melden",
           "poster": "Das EdgeDeck-Panel: links Uhr, Wetter und App-Tasten, in der Mitte CPU, GPU und Arbeitsspeicher, rechts Musik und Schnelltasten",
           "frame": "EdgeDeck läuft in deinem Browser mit Beispieldaten",
           "caption": 'Das ist das echte Panel, hier mit Beispieldaten. <span class="big">Probier es aus oder öffne ein Plugin.</span><span class="small">Wähle ein Plugin, um es zu öffnen.</span>',
           "back": "Zurück zur Hauptansicht", "full": "Demo im Vollbild öffnen", "theme": "Farbschema", "all": "Alle 23 Plugins",
           "copy": "Befehle kopieren", "copied": "Kopiert", "nocopy": "Kopieren ging nicht. Die Befehle sind markiert, drücke Strg+C",
           "scene": "Ein Schreibtisch im Maßstab: ein Spiel auf einem 27-Zoll-Monitor, darunter EdgeDeck auf dem langen, flachen Bildschirm", "needs": "Braucht:", "try": "Auf dem Panel ausprobieren",
           "scene_note": "Ein 27-Zoll-Monitor und ein Xeneon Edge, maßstabsgetreu"},
    "fr": {"skip": "Aller au contenu", "nav": "Menu principal", "plugins": "Plugins", "security": "Sécurité", "install": "Installation", "language": "Langue", "dark": "Thème sombre",
           "about": "EdgeDeck est un projet communautaire. Il n'est ni créé par Corsair ni affilié à Corsair. L'essentiel du code est écrit avec Claude Code et testé sur du vrai matériel par son développeur.",
           "source": "Code source", "settings": "Guide des réglages (en anglais)", "report": "Signaler un problème",
           "poster": "Le panneau EdgeDeck : horloge, météo et applications à gauche, processeur, carte graphique et mémoire au centre, musique et actions rapides à droite",
           "frame": "EdgeDeck dans votre navigateur, avec des données d'exemple",
           "caption": 'Voici le vrai panneau, ici avec des données d\'exemple. <span class="big">Essayez-le ou choisissez un plugin à ouvrir.</span><span class="small">Choisissez un plugin à ouvrir.</span>',
           "back": "Revenir à la vue principale", "full": "Ouvrir la démo en plein écran", "theme": "Thème", "all": "Les 23 plugins",
           "copy": "Copier ces commandes", "copied": "Copié", "nocopy": "Copie impossible. Les commandes sont sélectionnées, appuyez sur Ctrl+C",
           "scene": "Un bureau à l'échelle : un jeu sur un moniteur 27 pouces et EdgeDeck sur l'écran long et bas en dessous", "needs": "Il faut :", "try": "L'essayer sur le panneau",
           "scene_note": "Un moniteur 27 pouces et un Xeneon Edge, à l'échelle"},
    "es": {"skip": "Ir al contenido", "nav": "Menú principal", "plugins": "Plugins", "security": "Seguridad", "install": "Instalación", "language": "Idioma", "dark": "Tema oscuro",
           "about": "EdgeDeck es un proyecto de la comunidad. No lo hace Corsair ni está afiliado a Corsair. La mayor parte del código está escrita con Claude Code y su responsable la prueba en hardware real.",
           "source": "Código fuente", "settings": "Guía de ajustes (en inglés)", "report": "Informar de un problema",
           "poster": "El panel de EdgeDeck: reloj, tiempo y aplicaciones a la izquierda, CPU, GPU y memoria en el centro, música y acciones rápidas a la derecha",
           "frame": "EdgeDeck en tu navegador con datos de ejemplo",
           "caption": 'Este es el panel de verdad, aquí con datos de ejemplo. <span class="big">Pruébalo o elige un plugin para abrirlo.</span><span class="small">Elige un plugin para abrirlo.</span>',
           "back": "Volver a la vista principal", "full": "Abrir la demo a pantalla completa", "theme": "Tema", "all": "Los 23 plugins",
           "copy": "Copiar estos comandos", "copied": "Copiado", "nocopy": "No se ha podido copiar. Los comandos están seleccionados, pulsa Ctrl+C",
           "scene": "Un escritorio a escala: un juego en un monitor de 27 pulgadas y EdgeDeck en la pantalla larga y baja de debajo", "needs": "Necesita:", "try": "Probarlo en el panel",
           "scene_note": "Un monitor de 27 pulgadas y una Xeneon Edge, a escala"},
    "ru": {"skip": "Перейти к содержанию", "nav": "Главное меню", "plugins": "Плагины", "security": "Безопасность", "install": "Установка", "language": "Язык", "dark": "Тёмная тема",
           "about": "EdgeDeck — проект сообщества. Он не создан компанией Corsair и не связан с ней. Большая часть кода написана с помощью Claude Code и проверена разработчиком на настоящем оборудовании.",
           "source": "Исходный код", "settings": "Описание настроек (на английском)", "report": "Сообщить о проблеме",
           "poster": "Панель EdgeDeck: слева часы, погода и кнопки приложений, в середине процессор, видеокарта и память, справа музыка и быстрые действия",
           "frame": "EdgeDeck в вашем браузере с примерами данных",
           "caption": 'Это настоящая панель, здесь она работает с примерами данных. <span class="big">Попробуйте её или выберите плагин.</span><span class="small">Выберите плагин, чтобы открыть его.</span>',
           "back": "Вернуться на главный экран", "full": "Открыть демо на весь экран", "theme": "Тема", "all": "Все 23 плагина",
           "copy": "Скопировать команды", "copied": "Скопировано", "nocopy": "Не удалось скопировать. Команды выделены, нажмите Ctrl+C",
           "scene": "Стол в масштабе: игра на 27-дюймовом мониторе, а под ним EdgeDeck на длинном низком экране", "needs": "Нужно:", "try": "Попробовать на панели",
           "scene_note": "27-дюймовый монитор и Xeneon Edge, в масштабе"},
}
PICKS = "spotify steam obs macros youtube calendar finance cooling leagues claude pihole".split()  # on the front page; with the link to all of them they fill rows of 6, 4, 3 or 2
PANEL = """
  <div class="device" id="device">
    <div class="glow"></div><div class="spill"></div>
    <div class="glass">
      <picture><source media="(max-width: 52rem)" srcset="/img/phone.webp" width="1080" height="1600"><img id="poster" class="poster" src="/img/panel.webp" width="2560" height="720" alt="{poster}"></picture>
      <iframe id="panel" data-src="{demo}" title="{frame}" tabindex="-1"></iframe>
    </div>
  </div>

  <div class="wrap picker">
    <div class="now">
      <p id="caption" aria-live="polite">{caption}</p>
      <p class="ways"><button id="back" type="button" hidden>{back}</button> <a href="/demo/">{full}</a></p>
    </div>
    <ul class="picks" id="plugins" aria-label="{plugins}">{picks}<li><a href="{home}plugins/"><i class="tile"><svg viewBox="0 0 48 48" aria-hidden="true"><path d="M13 13h.01M24 13h.01M35 13h.01M13 24h.01M24 24h.01M35 24h.01M13 35h.01M24 35h.01M35 35h.01"/></svg></i>{all}</a></li></ul>
    <div class="themes" id="themes" role="group" aria-label="{theme}"></div>
  </div>"""
# widths and heights from the real screens: 597 x 336 mm (27 inch, 16:9) and 354 x 100 mm (Xeneon Edge)
SCENE = """  <figure class="scene">
    <div class="desk" role="img" aria-label="{scene}">
      <div class="monitor"><svg viewBox="0 0 320 180" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
        <defs><linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#27384a"/><stop offset="1" stop-color="#8fa3ab"/></linearGradient></defs>
        <path fill="url(#sky)" d="M0 0h320v180H0z"/><circle cx="228" cy="58" r="15" fill="#e8ddc4"/>
        <path fill="#5d7480" d="m0 112 46-38 30 24 44-46 52 54 38-28 40 32 34-22 36 26v66H0z"/><path fill="#3b515c" d="m0 134 60-26 52 22 58-30 64 32 42-16 44 20v44H0z"/>
        <path fill="#1d2b33" d="M0 180v-24l70-14 90 12 84-14 76 14v26z"/><path fill="#111a20" d="M150 180l8-34h4l8 34z"/>
        <path fill="#fff" fill-opacity=".85" d="M14 14h54v4H14zM14 21h36v3H14zM282 14h24v24h-24z"/></svg></div>
      <div class="foot"></div>
      <img class="strip" src="/img/shape-strip.webp" width="2560" height="720" alt="" loading="lazy">
    </div>
    <figcaption>{scene_note}</figcaption>
  </figure>"""
COMMANDS = """      <pre id="flathub" tabindex="0"><code>sudo apt install flatpak
flatpak remote-add --user --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo</code></pre>
      <p><button class="copy" id="copy" type="button" hidden>{copy}</button></p>"""


def read(*path):
    with open(os.path.join(HERE, *path), encoding="utf-8") as f:
        return f.read()


GROUPS = json.loads(read("plugins.json"))
PLUGINS = {p["id"]: p for g in GROUPS for p in g["plugins"]}


NO_SETUP = ("Nothing", "Kurulum istemez", "Keine Einrichtung", "Aucune configuration", "No hay que configurar", "Настройка не нужна")


def name(p, lang):
    return p.get("name_" + lang, p["name"])


def catalogue(lang):
    t, out = TEXT[lang], []
    for g in GROUPS:
        out.append(f'<section class="wrap group"><h2>{html.escape(g[lang])}</h2><div class="entries">')
        for p in g["plugins"]:
            what, needs = map(html.escape, p[lang])
            n = html.escape(name(p, lang))
            shot = "" if p.get("pic") is False else f'<img src="/img/plugins/{p["id"]}.webp" width="960" height="539" loading="lazy" alt="">'
            go = "" if p.get("pic") is False else f'<a href="{HOME[lang]}?plugin={p["id"]}" aria-label="{t["try"]}: {n}">{t["try"]}</a>'
            out.append(f'<article id="{p["id"]}">{shot}<h3>{n}</h3><p>{what}</p><p class="needs">{"" if needs.startswith(NO_SETUP) else t["needs"] + " "}{needs}</p>{go}</article>')
        out.append("</div></section>")
    return "\n".join(out)


def versioned(file):
    """A new address for each new version, so a browser never pairs a page with an old copy."""
    with open(os.path.join(HERE, file), "rb") as f:
        return f"/{file}?v={hashlib.sha256(f.read()).hexdigest()[:10]}"


def flag(lang):
    return f'<svg class="flag" viewBox="0 0 30 20" width="24" height="16" aria-hidden="true">{LANGUAGES[lang][1]}</svg>'


def page(lang, which, demo):
    t = TEXT[lang]
    path = "" if which == "index" else which + "/"
    title, description = PAGES[which][lang]
    texts = {k: t[k] for k in ("copy", "copied", "nocopy")}
    texts["plugins"] = {i: p[lang][0] for i, p in PLUGINS.items()}
    picks = "".join(f'<li><button type="button" data-id="{i}" aria-pressed="false"><i class="tile"><img src="/demo/plugins/{i}/icon.svg" width="28" height="28" alt=""></i>{html.escape(name(PLUGINS[i], lang))}</button></li>' for i in PICKS)
    body = read(lang, which + ".html").rstrip()
    script = ""
    if which == "index":
        script = f'<script type="application/json" id="texts">{json.dumps(texts, ensure_ascii=False).replace("<", chr(92) + "u003c")}</script>\n<script src="{versioned("site.js")}"></script>\n'
    values = {
        "panel": PANEL.format(**t, demo=demo, picks=picks, home=HOME[lang]), "scene": SCENE.format(**t), "commands": COMMANDS.format(**t),
        "catalogue": catalogue(lang) if which == "plugins" else "",
        "lang": lang, "page": which, "home": HOME[lang], "site": SITE, "script": script, "style.css": versioned("style.css"),
        "title": html.escape(title), "description": html.escape(description),
        "url": HOME[lang] + path, "flag": flag(lang), "code": lang.upper(), "font": "golos" if lang == "ru" else "archivo", "top.js": versioned("top.js"), "language": LANGUAGES[lang][0],
        "alternates": "\n".join(f'<link rel="alternate" hreflang="{code}" href="{SITE}{HOME[of]}{path}">' for code, of in [*zip(HOME, HOME), ("x-default", "en")]),
        "languages": "".join(f'<li><a href="{HOME[l]}{path}" lang="{l}" hreflang="{l}"{" aria-current=true" if l == lang else ""}>{flag(l)}{LANGUAGES[l][0]}</a></li>' for l in HOME),
        **{"t." + k: v for k, v in t.items()}, **{"at." + k: ' aria-current="page"' if k == which else "" for k in PAGES},
    }
    fill = lambda s: re.sub(r"\{\{([\w.]+)\}\}", lambda m: values[m[1]], s)  # an unknown name stops the build
    return fill(read("layout.html").replace("{{body}}", body))


def main(out):
    if os.path.isdir(out):
        shutil.rmtree(out)
    os.makedirs(out)
    for d in ("fonts", "img"):
        shutil.copytree(os.path.join(HERE, d), os.path.join(out, d))
    for f in ("style.css", "site.js", "top.js"):
        shutil.copy(os.path.join(HERE, f), out)
    shutil.copy(os.path.join(ROOT, "edgedeck", "server", "web", "icon.svg"), out)
    shutil.copy(os.path.join(ROOT, "docs", "images", "social-preview.png"), out)
    have = {d for d in os.listdir(os.path.join(ROOT, "edgedeck", "server", "plugins")) if os.path.isfile(os.path.join(ROOT, "edgedeck", "server", "plugins", d, "plugin.json"))}
    if have != set(PLUGINS):
        raise SystemExit(f"build: website/plugins.json and the app's plugins differ: {sorted(have ^ set(PLUGINS))}")
    subprocess.run([sys.executable, os.path.join(ROOT, "tools", "demo", "build.py"), os.path.join(out, "demo")], check=True)
    with open(os.path.join(out, "demo", "index.html"), "rb") as f:  # it names its own scripts by version, so this changes with any of them
        demo = f"/demo/index.html?bare&amp;v={hashlib.sha256(f.read()).hexdigest()[:10]}"
    urls = []
    for lang in HOME:
        for which in PAGES:
            url = HOME[lang] + ("" if which == "index" else which + "/")
            folder = os.path.join(out, *url.strip("/").split("/"))
            os.makedirs(folder, exist_ok=True)
            with open(os.path.join(folder, "index.html"), "w", encoding="utf-8") as f:
                f.write(page(lang, which, demo))
            urls.append(url)
    with open(os.path.join(out, "edge.html"), "w") as f:  # its address from before the website; old links still arrive here
        f.write('<!doctype html><meta charset="utf-8"><title>EdgeDeck</title><meta http-equiv="refresh" content="0; url=demo/edge.html"><a href="demo/edge.html">EdgeDeck on the Xeneon Edge</a>\n')
    for f in os.listdir(os.path.join(ROOT, "tools", "demo")):  # Google Search Console ownership file(s); must stay published
        if f.startswith("google") and f.endswith(".html"):
            shutil.copy(os.path.join(ROOT, "tools", "demo", f), out)
    day = time.strftime("%Y-%m-%d", time.gmtime())
    with open(os.path.join(out, "sitemap.xml"), "w") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                + "".join(f"  <url><loc>{SITE}{u}</loc><lastmod>{day}</lastmod></url>\n" for u in urls + ["/demo/"]) + "</urlset>\n")
    open(os.path.join(out, ".nojekyll"), "w").close()
    print("website in", out)


main(os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else "site"))
