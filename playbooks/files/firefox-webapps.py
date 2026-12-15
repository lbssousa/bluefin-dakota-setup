#!/usr/bin/env python3
"""Web apps do Firefox Flatpak como Taskbar Tabs ("Adicionar aba à barra de tarefas").

Chamado por playbooks/user/firefox-webapps.yml. Lê JSON do stdin:
  {"action":           "plan" | "apply" | "remove",
   "apps":             [{id, name, url, container?, icon?, scopes?}],
   "flatpak_id":       "org.mozilla.firefox",
   "exec_argv":        [como o lançador abre o Firefox],
   "try_exec":         binário exportado pelo Flatpak,
   "profiles_dirs":    [onde procurar o profiles.ini, na ordem],
   "profile":          nome do diretório do perfil ("" = o padrão do Firefox),
   "applications_dir": ~/.local/share/applications}
e escreve em stdout um JSON
  {"profile", "firefox_running", "registry_pending", "changes", "warnings"}.

O Firefox não tem CLI nem política para criar Taskbar Tabs. Este script grava
o que o próprio Firefox grava ao fixar uma aba (TaskbarTabsPin): a entrada no
taskbartabs/taskbartabs.json do perfil e um lançador em applications_dir,
sem o diálogo do portal DynamicLauncher para cada site. Cada web app tem um
id fixo (uuid5 do seu `id`), o mesmo em toda execução e em todo perfil.

O nome do lançador, <flatpak_id>.webapp-<id>.desktop, é também a classe da
janela do web app (TaskbarTabsWindowManager.getLinuxWindowClass), que o GNOME
Shell usa para associar a janela ao lançador (ícone e nome no dash).

O Firefox guarda o registro em memória e sobrescreve o arquivo: o registro só
é gravado com ele fechado. Aberto, só os lançadores dos web apps que o
registro já tem são gravados (um lançador de uma aba que o Firefox não conhece
faria ele recriá-la com outro id, sem lançador).

  plan    só diz se o registro precisa mudar e se o Firefox está aberto
  apply   grava o registro (se o Firefox estiver fechado), os ícones que
          faltam (rede) e os lançadores; tira os web apps que saíram da lista
  remove  tira tudo o que este script pôs (o registro, só com o Firefox
          fechado)

Ícones: o declarado em `icon` (URL), senão o maior do manifest ou dos
<link rel="icon"> do site, senão o favicon do Google; PNG de até 512px em
taskbartabs/icons/<uuid>.png, onde o Firefox guarda os dele. Baixados uma vez
(e de novo quando a origem muda); sem rede, o lançador usa o ícone do Firefox
até a próxima execução.
"""
import configparser
import io
import json
import os
import subprocess
import sys
import tempfile
import urllib.parse
import urllib.request
import uuid
import warnings
from html.parser import HTMLParser

try:
    from PIL import Image, UnidentifiedImageError
except ImportError:  # sem Pillow: só ícones PNG, sem redimensionar
    Image = None
    UnidentifiedImageError = OSError

# Ids fixos: o mesmo web app tem o mesmo id em todo perfil e toda execução.
NAMESPACE = uuid.UUID("8b0e3f5a-2c71-4d4e-9a3b-6f1c0d2e7a95")
MARKER = "X-Bluefin-Dakota-Setup=firefox-webapps"
# Web apps que este script criou e de onde veio cada ícone, no próprio perfil.
STATE_NAME = "bluefin-dakota-setup.json"
ICON_VERSION = "1"
ICON_SIZE = 512
USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64; rv:140.0) Gecko/20100101 Firefox/140.0"
# Chaves da entrada do registro que este script mantém; outras que o Firefox
# acrescente ficam.
REGISTRY_KEYS = ("id", "name", "scopes", "userContextId", "startUrl", "shortcutRelativePath")

result = {"profile": None, "firefox_running": False, "registry_pending": False,
          "changes": [], "warnings": []}


def change(msg):
    result["changes"].append(msg)


def warn(msg):
    result["warnings"].append(msg)


# ── Arquivos ─────────────────────────────────────────────────────────────


def read_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return default


def write_if_changed(path, data, mode=0o644):
    """Troca o arquivo inteiro, atomicamente, só se o conteúdo mudou."""
    binary = isinstance(data, bytes)
    raw = data if binary else data.encode("utf-8")
    if os.path.isfile(path) and not os.path.islink(path):
        with open(path, "rb") as f:
            if f.read() == raw:
                return False
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".firefox-webapps-")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(raw)
        os.chmod(tmp, mode)
        # Um symlink (aba fixada pelo portal) é trocado, não seguido.
        os.replace(tmp, path)
    except BaseException:
        os.unlink(tmp)
        raise
    change(f"gravado {path}")
    return True


def remove(path):
    try:
        os.unlink(path)
    except FileNotFoundError:
        return
    change(f"removido {path}")


# ── Firefox ──────────────────────────────────────────────────────────────


def default_profile(profiles_dirs, wanted):
    """O perfil com que o Firefox abre: o padrão desta instalação (seção
    [Install*] do profiles.ini), senão o [Profile*] com Default=1. Com
    `wanted`, o perfil com esse diretório. None se o Firefox nunca abriu."""
    for profiles_dir in profiles_dirs:
        ini_path = os.path.join(profiles_dir, "profiles.ini")
        if not os.path.exists(ini_path):
            continue
        if wanted:
            path = os.path.join(profiles_dir, wanted)
            return path if os.path.isdir(path) else None
        ini = configparser.ConfigParser(interpolation=None, strict=False)
        ini.optionxform = str
        ini.read(ini_path)
        for section in ini.sections():
            if section.startswith("Install") and ini[section].get("Default"):
                return os.path.join(profiles_dir, ini[section]["Default"])
        for section in ini.sections():
            if section.startswith("Profile") and ini[section].get("Default") == "1":
                path = ini[section]["Path"]
                relative = ini[section].get("IsRelative", "1") == "1"
                return os.path.join(profiles_dir, path) if relative else path
    return None


def firefox_running(flatpak_id):
    """Se o Firefox Flatpak deste usuário está aberto. O lock do perfil não
    serve: dentro do sandbox o Firefox é o PID 2, que no host sempre existe."""
    try:
        ps = subprocess.run(["flatpak", "ps", "--columns=application"],
                            capture_output=True, text=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        return False
    return flatpak_id in ps.stdout.split()


def container_ids(profile):
    """{nome: userContextId} dos containers do perfil (os das extensões de
    container criam os seus na primeira vez que o Firefox abre)."""
    data = read_json(os.path.join(profile, "containers.json"), {"identities": []})
    return {i["name"]: i["userContextId"]
            for i in data.get("identities", []) if i.get("public") and i.get("name")}


# ── Web apps ─────────────────────────────────────────────────────────────


def app_uuid(app):
    return str(uuid.uuid5(NAMESPACE, app["id"]))


def desktop_name(cfg, app):
    return f"{cfg['flatpak_id']}.webapp-{app['id']}"


def scope(pattern):
    host, _, path = pattern.partition("/")
    # Sem `prefix` o Firefox não abre a janela do web app.
    return {"hostname": host, "prefix": "/" + path}


def app_scopes(app):
    if app.get("scopes"):
        return [scope(p) for p in app["scopes"]]
    parts = urllib.parse.urlsplit(app["url"])
    return [scope(parts.hostname + parts.path.rstrip("/"))]


def wanted_entry(cfg, app, ids):
    return {
        "id": app_uuid(app),
        "name": app["name"],
        "scopes": app_scopes(app),
        "userContextId": ids.get(app.get("container"), 0),
        "startUrl": app["url"],
        "shortcutRelativePath": desktop_name(cfg, app) + ".desktop",
    }


def same_entry(current, wanted):
    return all(current.get(k) == wanted[k] for k in REGISTRY_KEYS)


def plan_registry(cfg, profile, apps, state):
    """O registro como deve ficar (dict) e se ele muda."""
    registry_path = os.path.join(profile, "taskbartabs", "taskbartabs.json")
    registry = read_json(registry_path, None) or {"version": 1, "taskbarTabs": []}
    tabs = registry.get("taskbarTabs", [])
    ids = container_ids(profile)
    wanted = [wanted_entry(cfg, app, ids) for app in apps]
    wanted_ids = {w["id"] for w in wanted}
    stale = set(state.get("managed", [])) - wanted_ids
    by_id = {t.get("id"): t for t in tabs}

    # Abas "sombra": as que o Firefox recria (com outro id e sem lançador)
    # quando um lançador aponta para um id que ele não conhece. Abrindo uma
    # URL, ele usa a primeira aba cujo escopo casa: uma sombra no mesmo site
    # e container rouba o web app.
    wanted_scopes = {(s["hostname"], w["userContextId"]) for w in wanted for s in w["scopes"]}

    def shadow(tab):
        return (tab.get("id") not in wanted_ids and not tab.get("shortcutRelativePath")
                and any((s.get("hostname"), tab.get("userContextId")) in wanted_scopes
                        for s in tab.get("scopes", [])))

    new_tabs = [t for t in tabs if t.get("id") not in wanted_ids | stale and not shadow(t)]
    for w in wanted:
        current = by_id.get(w["id"], {})
        new_tabs.append({**current, **w})
    pending = (
        any(not same_entry(by_id.get(w["id"], {}), w) for w in wanted)
        or any(t.get("id") in stale or shadow(t) for t in tabs)
    )
    for app in apps:
        if app.get("container") and app["container"] not in ids:
            warn(f"{app['name']}: o container {app['container']!r} ainda não existe no perfil "
                 f"(abre sem container; a extensão que o cria o faz na primeira vez que o "
                 f"Firefox abre: rode de novo depois)")
    return registry_path, {**registry, "taskbarTabs": new_tabs}, pending, stale, by_id


# ── Ícones ───────────────────────────────────────────────────────────────


def fetch(url, dest):
    """GET com os cabeçalhos de um Firefox: sem os Sec-Fetch-* o WhatsApp
    responde 400. `dest` é o Sec-Fetch-Dest (document, manifest, image)."""
    req = urllib.request.Request(url, headers={
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,*/*;q=0.8" if dest == "document" else "*/*",
        "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.8",
        "Sec-Fetch-Dest": dest,
        "Sec-Fetch-Mode": "navigate" if dest == "document" else "no-cors",
        "Sec-Fetch-Site": "none" if dest == "document" else "same-origin",
    })
    with urllib.request.urlopen(req, timeout=15) as r:
        return r.geturl(), r.read()


class IconLinks(HTMLParser):
    """Os <link rel="...icon..."> e o <link rel="manifest"> da página."""

    def __init__(self):
        super().__init__()
        self.icons, self.manifest = [], None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        rel = (a.get("rel") or "").lower().split()
        if tag != "link" or not a.get("href"):
            return
        if "manifest" in rel:
            self.manifest = a["href"]
        elif any("icon" in r for r in rel):
            self.icons.append((a["href"], a.get("sizes"), a.get("type")))


def icon_size(sizes):
    """Maior lado em "48x48 96x96" (0 se não declarado ou "any")."""
    best = 0
    for s in (sizes or "").lower().split():
        w, _, h = s.partition("x")
        if w.isdigit() and h.isdigit():
            best = max(best, int(w), int(h))
    return best


def site_icons(url):
    """Ícones que o site declara, do maior para o menor, sem SVG. No manifest,
    os de purpose "maskable" e "monochrome" ficam de fora."""
    host = urllib.parse.urlsplit(url).hostname
    final, html = fetch(url, "document")
    # Sem login, alguns sites redirecionam (ex. para accounts.google.com),
    # cujo ícone não é o do web app.
    if urllib.parse.urlsplit(final).hostname != host:
        return []
    page = IconLinks()
    page.feed(html.decode("utf-8", "replace"))
    found = [(urllib.parse.urljoin(final, href), icon_size(sizes), typ)
             for href, sizes, typ in page.icons]
    if page.manifest:
        manifest_url = urllib.parse.urljoin(final, page.manifest)
        try:
            manifest = json.loads(fetch(manifest_url, "manifest")[1])
        except (OSError, ValueError):
            manifest = {}
        for icon in manifest.get("icons", []):
            if "any" in icon.get("purpose", "any").split() and "src" in icon:
                found.append((urllib.parse.urljoin(manifest_url, icon["src"]),
                              icon_size(icon.get("sizes")), icon.get("type")))
    found = [(u, size) for u, size, typ in found
             if "svg" not in (typ or "") and not urllib.parse.urlsplit(u).path.endswith(".svg")]
    return [u for u, _ in sorted(dict(found).items(), key=lambda i: -i[1])]


def pixbuf_to_png(data):
    """Converte para PNG pelo GdkPixbuf da imagem, que lê formatos que o
    Pillow dela não lê (WebP, os únicos ícones do WhatsApp)."""
    try:
        import gi
        gi.require_version("GdkPixbuf", "2.0")
        from gi.repository import GdkPixbuf, GLib
    except (ImportError, ValueError):
        return None
    try:
        loader = GdkPixbuf.PixbufLoader()
        loader.write(data)
        loader.close()
        ok, png = loader.get_pixbuf().save_to_bufferv("png", [], [])
        return bytes(png) if ok else None
    except (GLib.Error, AttributeError):
        return None


def load_icon(url):
    """(imagem RGBA, maior lado) — sem Pillow, só PNG, como veio."""
    data = fetch(url, "image")[1]
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        try:
            if Image is not None:
                with Image.open(io.BytesIO(data)) as im:
                    im = im.convert("RGBA")
                    return im, max(im.size)
        except (OSError, ValueError, UnidentifiedImageError):
            pass
        data = pixbuf_to_png(data) or data
    if Image is None:
        if not data.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValueError("não é PNG")
        return data, int.from_bytes(data[16:20], "big")
    with Image.open(io.BytesIO(data)) as im:
        im = im.convert("RGBA")
        return im, max(im.size)


def best_icon(app):
    """O ícone de maior resolução: o declarado, os do site, ou o do Google.
    Os tamanhos declarados nem sempre batem com a imagem (o .ico não tem
    "sizes"), então baixa em ordem e fica com o maior de fato."""
    candidates = [app["icon"]] if app.get("icon") else []
    try:
        candidates += site_icons(app["url"])
    except OSError:
        pass
    labels = urllib.parse.urlsplit(app["url"]).hostname.split(".")
    # Último recurso; sem ícone para o host (ex. web.whatsapp.com), o domínio pai.
    candidates += [f"https://www.google.com/s2/favicons?domain={'.'.join(labels[i:])}&sz=256"
                   for i in range(len(labels) - 1)]
    best, best_size = None, 0
    for url in dict.fromkeys(candidates):
        try:
            im, size = load_icon(url)
        except (OSError, ValueError, UnidentifiedImageError):
            continue
        if size > best_size:
            best, best_size = im, size
        if best_size >= ICON_SIZE:
            break
    if best is None or Image is None:
        return best
    if best_size > ICON_SIZE:
        best.thumbnail((ICON_SIZE, ICON_SIZE), Image.LANCZOS)
    out = io.BytesIO()
    best.save(out, "PNG", optimize=True)
    return out.getvalue()


def update_icons(profile, apps, state):
    icons_dir = os.path.join(profile, "taskbartabs", "icons")
    done = state.setdefault("icons", {})
    for app in apps:
        tab_id = app_uuid(app)
        path = os.path.join(icons_dir, tab_id + ".png")
        source = f"{ICON_VERSION}:{app.get('icon') or app['url']}"
        if os.path.exists(path) and done.get(tab_id) == source:
            continue
        png = best_icon(app)
        if png is None:
            warn(f"{app['name']}: nenhum ícone baixado (sem rede?); fica o do Firefox até a próxima execução")
            continue
        write_if_changed(path, png)
        done[tab_id] = source


# ── Lançadores ───────────────────────────────────────────────────────────


def desktop_exec(argv):
    """Exec= conforme a Desktop Entry Specification: argumentos entre aspas,
    com ` $ " \\ escapados, e % dobrado."""
    def quote(arg):
        arg = "".join("\\" + c if c in '`$"\\' else c for c in arg)
        return '"' + arg.replace("%", "%%") + '"'
    return " ".join(quote(a) for a in argv)


def write_launcher(cfg, profile, app, entry):
    name = desktop_name(cfg, app)
    icon = os.path.join(profile, "taskbartabs", "icons", entry["id"] + ".png")
    argv = [*cfg["exec_argv"],
            # Os mesmos argumentos dos lançadores do próprio Firefox.
            "-taskbar-tab", entry["id"],
            "-new-window", app["url"],
            "-profile", profile,
            "-container", str(entry["userContextId"])]
    write_if_changed(os.path.join(cfg["applications_dir"], name + ".desktop"), "\n".join([
        "[Desktop Entry]",
        "Type=Application",
        "Version=1.5",
        f"Name={app['name']}",
        f"Icon={icon if os.path.exists(icon) else cfg['flatpak_id']}",
        f"Exec={desktop_exec(argv)}",
        f"TryExec={cfg['try_exec']}",
        f"StartupWMClass={name}",
        "Categories=Network;WebBrowser;",
        f"X-Flatpak={cfg['flatpak_id']}",
        MARKER,
        "",
    ]))


def our_launchers(cfg):
    """Lançadores que este script gravou: {nome do arquivo: caminho}."""
    found = {}
    apps_dir = cfg["applications_dir"]
    if not os.path.isdir(apps_dir):
        return found
    for entry in os.listdir(apps_dir):
        if not (entry.startswith(cfg["flatpak_id"] + ".webapp-") and entry.endswith(".desktop")):
            continue
        path = os.path.join(apps_dir, entry)
        try:
            with open(path, encoding="utf-8") as f:
                if MARKER in f.read().splitlines():
                    found[entry] = path
        except (OSError, UnicodeDecodeError):
            continue
    return found


# ── Ações ────────────────────────────────────────────────────────────────


def main():
    # O Pillow avisa no stderr de cada formato que não lê (o GdkPixbuf lê).
    warnings.filterwarnings("ignore")
    cfg = json.load(sys.stdin)
    action = cfg["action"]
    apps = cfg["apps"] if action != "remove" else []
    ids = [a["id"] for a in apps]
    if len(set(ids)) != len(ids):
        sys.exit("firefox-webapps: ids repetidos na lista de web apps")

    profile = default_profile(cfg["profiles_dirs"], cfg.get("profile") or "")
    running = firefox_running(cfg["flatpak_id"])
    result["firefox_running"] = running

    if profile is None:
        if action == "remove":
            for path in our_launchers(cfg).values():
                remove(path)
        print(json.dumps(result))
        return
    profile = os.path.realpath(profile)
    result["profile"] = profile

    state_path = os.path.join(profile, "taskbartabs", STATE_NAME)
    state = read_json(state_path, {})
    registry_path, registry, pending, stale, current = plan_registry(cfg, profile, apps, state)
    result["registry_pending"] = pending
    if action == "plan":
        print(json.dumps(result))
        return

    if pending and not running:
        write_if_changed(registry_path, json.dumps(registry, ensure_ascii=False, indent=2) + "\n")
        current = {t["id"]: t for t in registry["taskbarTabs"]}
        state["managed"] = sorted(app_uuid(a) for a in apps)
        for tab_id in stale:
            remove(os.path.join(profile, "taskbartabs", "icons", tab_id + ".png"))
            state.get("icons", {}).pop(tab_id, None)
    elif pending:
        warn("o Firefox está aberto e guarda o registro das Taskbar Tabs em memória: "
             "o registro não foi gravado. Feche-o e rode `just apply firefox-webapps`.")
    else:
        state["managed"] = sorted(app_uuid(a) for a in apps)

    if apps:
        update_icons(profile, apps, state)

    wanted_launchers = set()
    for app in apps:
        entry = current.get(app_uuid(app))
        if entry is None:
            continue  # ainda fora do registro: sem lançador, para não criar sombra
        wanted_launchers.add(desktop_name(cfg, app) + ".desktop")
        write_launcher(cfg, profile, app, entry)
    for name, path in our_launchers(cfg).items():
        if name not in wanted_launchers:
            remove(path)

    if action == "remove" and not state.get("managed"):
        remove(state_path)
    elif state:
        write_if_changed(state_path, json.dumps(state, indent=2, sort_keys=True) + "\n")

    print(json.dumps(result))


if __name__ == "__main__":
    main()
