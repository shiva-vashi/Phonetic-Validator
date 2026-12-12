After any LLM prompt change (`data/prompts/`), run the stress test: `python scripts/stress_lookup.py`.

## Installing a GitHub release on this machine

When the user creates a GitHub release (Actions → Create Release) and asks to get or install it:

1. Run `python scripts/install_release.py` for the latest release, or `python scripts/install_release.py X.Y.Z`
   for a given one. It downloads the release's wheel into the packages folder (`D:\Work\.Python Custom Pkgs`),
   pip-installs that exact version and checks it. For another app's environment, add
   `--python <that env's python.exe>`.
2. Optionally check a lookup: `python -c "import phonetic_validator as p; print(p.lookup('bhairava')['respelling'])"`
   from outside the project folder should print `By-ruh-vuh`. Ollama warnings are fine if Ollama isn't running.
3. Sync this checkout: `git fetch --tags --force`, `git pull --ff-only` on `main`, and move `stage` to
   `origin/stage`, so local branches and tags match GitHub's.

If the script says the release has no wheel (made before the wheel step existed), offer to build it locally
with `python -m build --wheel --outdir "D:\Work\.Python Custom Pkgs"` from that tag instead.
