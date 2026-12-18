# Example workflow

This repository keeps the method used to copy a web game's files into GitHub and publish it on GitHub Pages. The first example is [GLAXYIAS/class-of-09s](https://github.com/GLAXYIAS/class-of-09s).

## 1. The old Veck.io method

In [GLAXYIAS/veck.io](https://github.com/GLAXYIAS/veck.io), the first workflow (`.github/workflows/deploy-veck.yml`, see the old commits) did four things:

1. Download the exact build files with `curl`.
2. Check their SHA-256 hashes.
3. Store the build files in the repository.
4. Publish the `site/` folder with GitHub Pages.

The build files were kept in the repository, and later changes were deployed by a small Pages workflow.

## 2. What we did for Class of '09

`xque.dev` shows three Class of '09 games in its "Class of 09" window, but the games are not on xque.dev. The page loads three Netlify sites in an iframe:

| Game | Source site | Files | Size |
| --- | --- | ---: | ---: |
| Class of '09 | `https://visionary-kashata-ba7c3e.netlify.app/` | 640 | 805 MB |
| Class of '09: The Re-Up | `https://tiny-scone-143cb7.netlify.app/` | 917 | 1,220 MB |
| Class of '09: The Flip Side | `https://superlative-snickerdoodle-4e9895.netlify.app/` | 1,018 | 1,133 MB |

The links were inside the xque.dev JavaScript bundle (`VN` component).

Each site is a Ren'Py web game. Its `pwa_catalog.json` lists every file the build needs: `index.html`, `game.zip`, `renpy.js`, `renpy-pre.js`, `renpy.data`, `renpy.wasm`, `service-worker.js`, icons, and all loose `game/` media. Two files are not in that list and must be added: `favicon.ico` and `pwa_catalog.json` itself.

### The steps

1. Create the new repository and turn on Pages with **Source: GitHub Actions**.
2. Add `mirror.config.json` with your GitHub `owner`, `repo`, and `branch`, plus each game's slug, title, source URL, catalog name, and extra files. The raw GitHub address is built from `owner`, `repo`, and `branch`.
3. Add `scripts/mirror.py`. It downloads every listed file, computes its SHA-256 hash, writes `manifests/<slug>.sha256`, then commits and pushes each game. Later runs check the stored files against the saved hashes. Run the workflow with **Download fresh copies** checked to accept changes from the source sites.
4. Add `scripts/build_pages.py`. It copies the landing page and each game's core files (`index.html`, `game.zip`, Ren'Py runtime, icons) into `_site` and patches the deployed `index.html` and `service-worker.js`.
5. Add `.github/workflows/mirror.yml`. It runs both scripts, uploads `_site`, and deploys GitHub Pages.

### Why the media is loaded from raw GitHub

A GitHub Pages site must stay under 1 GB, but the full files are about 3.1 GB. The Pages site keeps each game's page, runtime, `game.zip`, and icons (about 270 MB in total). The loose media in `game/` stays in the same repository and is loaded from `raw.githubusercontent.com`. The patched service worker sends `game/...` requests there, and the patched `index.html` waits for the service worker before Ren'Py starts. Every game file still comes from the repository, and nothing is re-encoded.

## 3. Files for next time

Copy these into a new repository:

- `example/mirror.config.json` -> `mirror.config.json` (edit the owner, repo, branch, and games)
- `example/mirror.py` -> `scripts/mirror.py`
- `example/build_pages.py` -> `scripts/build_pages.py`
- `example/mirror.yml` -> `.github/workflows/mirror.yml`

Then upload all files in one push or run the workflow by hand. The workflow needs `contents: write`, `pages: write`, and `id-token: write`.

## 4. Check it works

1. Compare `manifests/<slug>.sha256` with a separate local download. They must match.
2. Open `https://<user>.github.io/<repo>/<slug>/` and wait for the game menu to appear.
3. In the browser network log, confirm files under `game/` return 200 from `raw.githubusercontent.com`.
4. Check that no request failed and the game can start a new game.
5. Check the Pages artifact is under 900 MB.

## 5. If the next game is different

- The `mirror.py` script works for any site that has a `pwa_catalog.json` or a fixed list of file names. For a site with no catalog, put the file list in the config or adapt the script.
- The `build_pages.py` patch is written for Ren'Py web builds (it matches the exact `<script>` block and `fetchAndCache` function in their `index.html` and `service-worker.js`). For another game engine, change the patch in `build_pages.py` to match that game's files.
- If the full site is under 1 GB, edit `build_pages.py` to copy every file into `_site` and skip the service worker patch.

## Credits

Class of '09 and its assets belong to SBN3. This method was used at the repository owner's request, who confirmed permission to use and extract these files. The Class of '09 web builds were decompiled and hosted by xque.dev.
