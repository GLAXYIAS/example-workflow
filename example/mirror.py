#!/usr/bin/env python3
"""Download, verify, and store the mirrored game files."""
import concurrent.futures
import hashlib
import json
import os
import shutil
import subprocess
import time
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
with open(os.path.join(ROOT, "mirror.config.json"), encoding="utf-8") as f:
    CFG = json.load(f)
REFRESH = os.environ.get("REFRESH", "false").lower() == "true"
WORKERS = int(os.environ.get("WORKERS", "12"))
MANIFESTS = os.path.join(ROOT, "manifests")


def git(*args):
    print("+ git", " ".join(args), flush=True)
    return subprocess.run(["git", *args], cwd=ROOT, check=True)


def commit_and_push(paths, message):
    git("add", "-A", "--", *paths)
    if subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=ROOT).returncode == 0:
        print("No changes to commit:", message, flush=True)
        return
    git("commit", "-m", message)
    branch = CFG.get("branch", "main")
    for attempt in range(3):
        try:
            git("push", "origin", "HEAD:" + branch)
            return
        except subprocess.CalledProcessError:
            if attempt == 2:
                raise
            git("pull", "--rebase", "origin", branch)


def fetch_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def download(url, dest, attempts=4):
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    tmp = dest + ".part"
    last = None
    for attempt in range(attempts):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=180) as r, open(tmp, "wb") as out:
                if r.status != 200:
                    raise RuntimeError("HTTP %s" % r.status)
                shutil.copyfileobj(r, out, 1024 * 1024)
            os.replace(tmp, dest)
            return
        except Exception as e:
            last = e
            if os.path.exists(tmp):
                os.remove(tmp)
            time.sleep(1 + attempt * 2)
    raise RuntimeError("Could not download %s: %s" % (url, last))


def read_manifest(slug):
    path = os.path.join(MANIFESTS, slug + ".sha256")
    rows = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.rstrip("\n")
                if line:
                    digest, rel = line.split("  ", 1)
                    rows[rel] = digest
    return rows


def write_manifest(slug, rows):
    os.makedirs(MANIFESTS, exist_ok=True)
    path = os.path.join(MANIFESTS, slug + ".sha256")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        for rel in sorted(rows):
            f.write("%s  %s\n" % (rows[rel], rel))


def mirror_game(game):
    slug = game["slug"]
    base = game["source"].rstrip("/") + "/"
    target = os.path.join(ROOT, slug)
    old_manifest = read_manifest(slug)
    manifest = dict(old_manifest)
    catalog_url = urllib.parse.urljoin(base, game.get("catalog", "pwa_catalog.json"))
    files = None
    if not manifest or REFRESH:
        catalog = fetch_json(catalog_url)
        files = list(dict.fromkeys(list(catalog["files"]) + list(game.get("extra", []))))
        print("%s: source lists %d files" % (slug, len(files)), flush=True)
    if not files:
        files = sorted(manifest)

    todo = []
    for rel in files:
        dest = os.path.join(target, rel)
        expected = manifest.get(rel)
        if os.path.isfile(dest):
            actual = sha256_file(dest)
            if expected is None or actual == expected:
                manifest[rel] = actual
                continue
            if not REFRESH:
                raise RuntimeError("%s differs from the saved hash; use refresh=true" % rel)
        todo.append((rel, expected))
    print("%s: %d to download, %d already stored" % (slug, len(todo), len(files) - len(todo)), flush=True)

    def work(item):
        rel, expected = item
        url = base + urllib.parse.quote(rel, safe="/")
        dest = os.path.join(target, rel)
        download(url, dest)
        actual = sha256_file(dest)
        if expected and not REFRESH and actual != expected:
            raise RuntimeError(
                "Hash mismatch for %s: expected %s, got %s. Run with refresh=true to accept a new source."
                % (rel, expected, actual)
            )
        return rel, actual

    rows = dict(manifest)
    done = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=WORKERS) as ex:
        for rel, digest in ex.map(work, todo):
            rows[rel] = digest
            done += 1
            if done % 50 == 0 or done == len(todo):
                print("%s: downloaded %d/%d" % (slug, done, len(todo)), flush=True)

    if REFRESH:
        keep = set(files)
        for dp, dn, fn in os.walk(target, topdown=False):
            for name in fn:
                p = os.path.join(dp, name)
                rel = os.path.relpath(p, target).replace(os.sep, "/")
                if rel not in keep:
                    os.remove(p)
            for name in dn:
                p = os.path.join(dp, name)
                if not os.listdir(p):
                    os.rmdir(p)

    write_manifest(slug, rows)
    verb = "Update" if old_manifest else "Add"
    commit_and_push([slug, "manifests/" + slug + ".sha256"], "%s %s build files" % (verb, game["title"]))


def main():
    for game in CFG["games"]:
        mirror_game(game)
    print("Done.", flush=True)


if __name__ == "__main__":
    main()
