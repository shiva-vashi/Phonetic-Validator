"""
Phonetic Validator: validate and regenerate Sanskrit pronunciations as IPA for Kokoro TTS.

Usage:
    python main.py <pronunciations.json>                   # validate all entries, write to output/
    python main.py <pronunciations.json> -o <dir>          # write to a custom output directory
    python main.py <pronunciations.json> --word "shiva"    # test a single word
    python main.py <pronunciations.json> -v                # verbose logging
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from phonetic_validator.cli import main

if __name__ == "__main__":
    main()
