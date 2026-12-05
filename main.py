"""
Phonetic Validator: validate and regenerate Sanskrit pronunciations as respellings for Kokoro TTS.

Usage (see docs/reference/api-reference.md and docs/reference/pipeline.md):
    python main.py --build-dicts                    # download and index the dictionaries in config.json
    python main.py <pronunciations.json>            # full pipeline, including the LLM steps, into output/
    python main.py [pronunciations.json] --no-llm   # skip the LLM source and LLM picker
    python main.py [pronunciations.json] --stats    # also print source and confidence breakdown
    python main.py --word "shiva"                   # show every source's candidates for one word
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from phonetic_validator.cli import main

if __name__ == "__main__":
    main()
