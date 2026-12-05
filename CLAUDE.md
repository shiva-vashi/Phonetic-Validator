After any LLM prompt change (`data/prompts/`), run the stress test: `python scripts/stress_lookup.py`.

## Installing a GitHub release on this machine

When the user creates a GitHub release (Actions → Create Release) and asks to get or install it:

1. Download the release's wheel into the local packages folder (the `PIP_FIND_LINKS` folder). Use the tag the
   user names, or omit it for the latest release:
   `gh release download vX.Y.Z -R shiva-vashi/Phonetic-Validator -p "*.whl" -D "D:\Work\cuustom pkgs" --clobber`
2. Install it, pinned to that version: `python -m pip install --upgrade "phonetic-validator==X.Y.Z"`.
   This installs into the default Python. If the user names another app or environment, use that one's
   `python` instead.
3. Verify: `python -c "import phonetic_validator as p; print(p.__version__, p.lookup('bhairava')['respelling'])"`
   should print the new version and `By-ruh-vuh`. `PHONETIC_VALIDATOR_HOME` must point at this project
   folder for the lookup to find `config.json` and `data/`.
4. Sync this checkout: `git fetch --tags --force`, then `git pull` on `main` (and `stage` if checked out),
   so the local tag matches GitHub's.

If the release has no `.whl` asset (made before the wheel step existed), say so and offer to build it
locally with `python -m build --wheel --outdir "D:\Work\cuustom pkgs"` from that tag instead.
