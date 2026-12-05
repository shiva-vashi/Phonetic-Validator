---
title: Original Design Notes
status: historical
last_updated: 2026-12-05
---

[Docs](../INDEX.md) › History › Design Notes

# Original Design Notes

> **Historical document.** This is the plan written before the tool was built. Parts were built differently:
> the output is English respellings, not `/IPA/` values ([ADR-003](../architecture/09-decisions.md#adr-003-respellings-instead-of-ipa-as-output));
> there is no Wiktionary resolver, `cache/` folder or `lang: hindi` tag; LLM caches live in `output/`.
> The current design is in [architecture](../architecture/01-introduction.md). Keep this for the reasoning
> and for the corrections confirmed by ear below.

A standalone tool that validates and regenerates the Sanskrit pronunciation list used by the
shiva-vashi YouTube voiceover. It is **independent of the YouTube Automation repo**: it reads a
`pronunciations.json` file and writes a new `pronunciations.validated.json` next to it. Nothing in
the automation changes until that file is adopted.

## Why

`channels/shiva-vashi/pronunciations.json` holds ~1,250 hand-written English respellings
(e.g. `"Rudra": "Roo-druh"`). Problems found while reviewing it by hand:

- The keys are loose romanizations without diacritics, so vowel length and nasals are lost
  ("Lalita" is *lalitā*; "Shankara" is *śaṅkara*). Respellings drift because each was guessed.
- The respelling convention can't be applied mechanically. A bulk rewrite (uh → a, oo → uu,
  Shun → Shan) was tried and reverted; the right answer depends on the word.
- Hand review of 1,250 entries in tables is slow.

Corrections confirmed by ear during review (these are **manual overrides** and must never be
overwritten):

| Word | Respelling |
|---|---|
| Bhakti | Bak-ti |
| Bhagavad | Bha-ga-vad |
| Ashtavakra | Asta-Vak-ruh |
| Shankaracharya | Shan-kuh-raa-chaar-yuh |
| Lalita | Laa-li-taa |

Also confirmed as correct as written: Advaita (`Ud-vy-tuh`), Mahadev (`Muh-haa-dayv` — "dev" is
said "dhe-uh", not English "dev"), and every entry in the Schools, Scriptures and Concepts
sections. "Shun" vs "Shan" depends on the word.

## Key finding: the TTS takes IPA directly

The automation uses **Kokoro** (misaki English G2P). Its pronunciation loader
(`ops/pronunciation.py`) already accepts a value written as IPA between slashes:

```json
"Shiva": "/ʃˈivə/"
```

Kokoro then says those exact phonemes, and subtitles still show "Shiva". So this tool generates
**IPA**, not English respellings, which removes the "uh vs a / Shun vs Shan" guessing entirely.

Catch: Kokoro only knows misaki's English phoneme set. Sanskrit sounds it lacks are mapped once,
in a fixed table, to the nearest sound it has (see below).

## Pipeline

```
key (loose spelling)
  → exact Sanskrit form (IAST)        resolvers, cached
  → IPA                               deterministic rules
  → Kokoro phoneme set                fixed mapping table
  → "/…/" value in validated.json
```

### 1. Resolve the exact form (IAST)

Tried in order; the first confident answer wins:

1. **Monier-Williams dictionary** (Cologne digital Sanskrit dictionaries), local and offline.
   Headwords are indexed with diacritics stripped, so "lalita" finds `lalitā`.
2. **Wiktionary / Wikipedia** for proper names missing from the dictionary (Dhrishtadyumna,
   Abhinavagupta, Kshemaraja); the article's first line usually gives the IAST form.
3. **LLM** best guess of the IAST form.
4. **Rule-based transliteration** of the loose spelling, as a last resort.

Every lookup is cached, so reruns are offline and reproducible. Source choice: "whatever is
best" — dictionary first because it is authoritative and offline.

### 2. Special cases, all handled automatically

| Case | Example | Handling |
|---|---|---|
| Ambiguous | Kala → *kalā* or *kāla* | Choose from the sentence the word is used in (LLM with context); otherwise the most common sense |
| Not found | Kotwal, Bholenath | Fall back through the resolver chain |
| Hindi form | Mahadev, Kedarnath (drop final *a*) | See "Language" below |
| Anglicised | Vedas, Upanishads, Vedantic | Resolve the stem, add the English ending back |
| Phrases | Om Namah Shivaya | Resolve word by word, join |

### 3. Language: Sanskrit first, Hindi fallback

- Default is Sanskrit pronunciation, keeping the final *a* (*mahādeva*).
- Hindi pronunciation is used only when:
  - the word isn't found as Sanskrit at all, or
  - the key itself is clearly a Hindi form (it drops the final *a* where the Sanskrit has one:
    Mahadev vs Mahadeva, Kedarnath vs Kedaranatha).
- Every fallback is tagged `"lang": "hindi"`.

### 4. IAST → Kokoro IPA mapping (fixed table)

Kokoro has no aspirates or retroflex consonants, so they fold to the nearest sound. Initial table,
to be tuned by ear:

| Sanskrit | Kokoro IPA | Note |
|---|---|---|
| a (short) | ə | schwa |
| ā | ɑ | long a |
| i / ī | ɪ / i | |
| u / ū | ʊ / u | |
| e | eɪ | |
| o | oʊ | |
| ai / au | aɪ / aʊ | |
| ṛ | ɹɪ | |
| kh gh ch jh ṭh ḍh th dh ph bh | k ɡ ʧ ʤ t d t d p b | aspiration dropped |
| ṭ ḍ ṇ | t d n | retroflex → dental |
| ś ṣ | ʃ | |
| ṅ ñ | ŋ n | |
| ṃ (anusvāra) | nasal matching the next consonant, else m | |
| ḥ (visarga) | h, or dropped at word end | |
| jñ | ɡj | said "gya" |

Stress marks (`ˈ`) are placed by a simple Sanskrit stress rule (heavy penultimate syllable, else
antepenultimate).

## Policies

- **Fully automatic.** The run never stops for a decision. Every word gets a value.
- **Confidence on every entry.** Low-confidence choices go to a review log. Review is optional and
  non-blocking: an audit you can skim when you have time.
- **Manual entries always win.** Words corrected by ear are marked `manual` and never regenerated.
  Fixing a word once adds it to the manual set, so the same mistake never comes back.
- **Run by hand over the whole JSON.** It is not wired into the video pipeline.
- **Independent repo.** Lives in `D:\Work\Orgs\shiva-vashi\Phonetic-Validator`, has no imports from
  the YouTube Automation repo, and only reads and writes JSON files.

## Files

Input (read only):
- `pronunciations.json` — the current hand-written list.

Output (next to the input, or in a chosen folder):

`pronunciations.validated.json` — drop-in format for the automation (`word → "/IPA/"` or the manual
respelling), plus metadata in a parallel section:

```json
{
  "_note": "Generated by Phonetic-Validator. Manual entries are kept as written.",
  "Lalita": "Laa-li-taa",
  "Rudra": "/ɹˈʊdɹə/",
  "_meta": {
    "Lalita": { "status": "manual" },
    "Rudra":  { "iast": "rudra", "source": "mw", "lang": "sanskrit", "confidence": "high" }
  }
}
```

`pronunciations.review.json` — the non-blocking audit log:

```json
"Kala": {
  "reason": "ambiguous",
  "candidates": ["kalā (art, part)", "kāla (time)"],
  "chosen": "kalā",
  "confidence": "low"
}
```

Reasons: `ambiguous`, `not_found`, `hindi_form`, `anglicised`, `mismatch` (generated differs
from the current hand respelling), `llm_guess`, `rule_fallback`.

Cache: `cache/` — resolver results, so reruns don't go online again.

## Rollout

1. Generate `pronunciations.validated.json` alongside the current file (nothing replaced).
2. A/B test: render sample sentences with both files via
   `py main.py --test-pronunciation "<sentence>" --channel shiva-vashi` and compare by ear.
3. Tune the IPA mapping table from what sounds off.
4. Adopt by replacing (or layering) the channel's `pronunciations.json`.

## Optional extras (later)

- Audio check: synthesize review-log words with Kokoro, transcribe with speech-to-text, and compare
  against the expected phonemes. Noisy, so it would only raise warnings.
- Scan new video scripts for Sanskrit words missing from the list.

## Open decisions

- Replace the respellings in `pronunciations.json` directly, or keep the new file separate for A/B
  testing first (recommended: separate first).
- Which LLM and API key the LLM resolver uses.
- Downloading the Monier-Williams data (one-time download, needs your go-ahead).
