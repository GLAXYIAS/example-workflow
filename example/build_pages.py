#!/usr/bin/env python3
"""Build the small GitHub Pages site and patch Ren'Py to load media from raw GitHub."""
import json
import os
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
with open(os.path.join(ROOT, "mirror.config.json"), encoding="utf-8") as f:
    CFG = json.load(f)
SOURCE = os.environ.get("SOURCE_DIR", ROOT)
SITE = os.path.join(ROOT, CFG.get("pages_dir", "_site"))
RAW_BASE = "https://raw.githubusercontent.com/%s/%s/%s" % (
    CFG["owner"], CFG["repo"], CFG.get("branch", "main")
)

OLD_HTML = """  <script>
      // The URL to game.zip, relative to the URL of this file.
      window.gameZipURL = 'game.zip';

      // Register the service worker.
      if (navigator.serviceWorker) {
          if (!navigator.serviceWorker.controller) {
              navigator.serviceWorker.register('./service-worker.js', { updateViaCache: 'all' });
          }
      }
  </script>
  <script src="renpy-pre.js"></script>
  <script async type="text/javascript" src="renpy.js"></script>"""

NEW_HTML = """  <script>
      // The URL to game.zip, relative to the URL of this file.
      window.gameZipURL = 'game.zip';

      // The large media files live in the repository on raw.githubusercontent.com,
      // because a GitHub Pages site must stay under 1 GB. Start Ren'Py only after
      // the service worker that redirects those files controls this page.
      (function () {
        var loading = false;
        function start() {
          if (loading) return;
          loading = true;
          var pre = document.createElement('script');
          pre.src = 'renpy-pre.js';
          pre.onload = function () {
            var main = document.createElement('script');
            main.async = true;
            main.src = 'renpy.js';
            document.body.appendChild(main);
          };
          document.body.appendChild(pre);
        }
        if (!navigator.serviceWorker) { start(); return; }
        navigator.serviceWorker.register('./service-worker.js', { updateViaCache: 'all' }).then(function () {
          return navigator.serviceWorker.ready;
        }).then(function () {
          if (navigator.serviceWorker.controller) { start(); return; }
          navigator.serviceWorker.addEventListener('controllerchange', start, { once: true });
          setTimeout(start, 3000);
        }).catch(start);
      })();
  </script>"""

SW_HELPER = """
/* Load the large game media from the repository on raw.githubusercontent.com.
   The Pages artifact stays under the 1 GB Pages limit, while every game file
   is still stored in this repository. */
var RAW_BASE = '__RAW_BASE__/__SLUG__/';
var GAME_TYPES = {
    webm: 'video/webm', mp3: 'audio/mpeg', png: 'image/png', jpg: 'image/jpeg',
    jpeg: 'image/jpeg', webp: 'image/webp', gif: 'image/gif', ogg: 'audio/ogg', wav: 'audio/wav'
};
function rawUrlFor(url) {
    try {
        var scope = new URL(self.registration.scope);
        var u = new URL(url);
        if (u.origin !== scope.origin) return null;
        var scopePath = decodeURIComponent(scope.pathname);
        var path = decodeURIComponent(u.pathname);
        if (path.indexOf(scopePath + 'game/') !== 0) return null;
        var rel = path.slice(scopePath.length);
        return RAW_BASE + rel.split('/').map(encodeURIComponent).join('/') + u.search;
    } catch (e) {
        return null;
    }
}
async function fetchGame(request) {
    var raw = rawUrlFor(request.url);
    if (!raw) return fetch(request);
    // Raw GitHub hides Content-Range from cross-origin fetches. A 206 reply
    // would arrive without that header and video players reject it. Fetch the
    // whole file (a 200 reply) and let the browser buffer it instead.
    var response = await fetch(raw, { mode: 'cors', credentials: 'omit' });
    var ext = (new URL(raw).pathname.split('.').pop() || '').toLowerCase();
    var type = GAME_TYPES[ext];
    if (type) {
        // Raw GitHub marks many .webm files as audio/webm or application/octet-stream.
        // All game media files with these extensions get the correct type here.
        var h = new Headers(response.headers);
        h.set('content-type', type);
        return new Response(response.body, { status: response.status, statusText: response.statusText, headers: h });
    }
    return response;
}
"""


def replace_once(text, old, new, label):
    count = text.count(old)
    if count != 1:
        raise RuntimeError("%s: expected 1 match, found %d" % (label, count))
    return text.replace(old, new, 1)


def read_text(path):
    # The source files use CRLF line endings. Universal newlines turns them into
    # LF so the patch strings below match, and the deployed copies are written as LF.
    with open(path, encoding="utf-8") as f:
        return f.read()


def patch_html(path):
    text = replace_once(read_text(path), OLD_HTML, NEW_HTML, path)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def patch_worker(path, slug):
    text = read_text(path)
    helper = SW_HELPER.replace("__RAW_BASE__", RAW_BASE).replace("__SLUG__", slug)
    text = replace_once(text, "async function fetchAndCache(request) {", helper + "\nasync function fetchAndCache(request) {", path)
    text = replace_once(text, "const response = await fetch(request);", "const response = await fetchGame(request);", path)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def build():
    if os.path.exists(SITE):
        shutil.rmtree(SITE)
    os.makedirs(SITE)
    for name in ("index.html", ".nojekyll"):
        src = os.path.join(ROOT, name)
        if os.path.isfile(src):
            shutil.copy2(src, os.path.join(SITE, name))
    for game in CFG["games"]:
        slug = game["slug"]
        src_root = os.path.join(SOURCE, slug)
        if not os.path.isdir(src_root):
            raise RuntimeError("Missing game folder: " + src_root)
        dest_root = os.path.join(SITE, slug)
        os.makedirs(dest_root)
        for name in sorted(os.listdir(src_root)):
            if name == "game":
                continue
            src = os.path.join(src_root, name)
            dst = os.path.join(dest_root, name)
            if os.path.isdir(src):
                shutil.copytree(src, dst)
            else:
                shutil.copy2(src, dst)
        patch_html(os.path.join(dest_root, "index.html"))
        patch_worker(os.path.join(dest_root, "service-worker.js"), slug)
        print("Built", slug, flush=True)
    total = 0
    for dp, dn, fn in os.walk(SITE):
        for name in fn:
            total += os.path.getsize(os.path.join(dp, name))
    print("Pages site: %.1f MB" % (total / 1000000), flush=True)
    if total >= 900000000:
        raise RuntimeError("Pages site is too large: %d bytes" % total)


if __name__ == "__main__":
    build()
