"""
Phonetic Validator: validate and regenerate Sanskrit pronunciations as IPA for Kokoro TTS.

Usage:
    python main.py <pronunciations.json>                        # validate all entries, write to output/
    python main.py <pronunciations.json> -o <dir>               # write to a custom output directory
    python main.py <pronunciations.json> -v                     # verbose logging
    python main.py --word "shiva"                               # test a single word's IPA
    python main.py --word "shankaracharya"                      # test resolver + IPA for any word
    python main.py --build-mw                                   # download and build the MW dictionary index
    python main.py --stats <pronunciations.json>                # show resolution stats without writing files
    python main.py <pronunciations.json> --llm                    # use Ollama LLM to pick best candidate for ambiguous entries
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from phonetic_validator.cli import main

if __name__ == "__main__":
    main()
