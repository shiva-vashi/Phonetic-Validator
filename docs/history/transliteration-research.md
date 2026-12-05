---
title: Transliteration Research
status: background
last_updated: 2026-12-05
---

[Docs](../INDEX.md) › History › Transliteration Research

# Transliteration Research

> **Background reading.** General notes on Sanskrit/Hindi transliteration schemes and Python libraries,
> gathered while designing the tool. None of these libraries is used: the project converts SLP1 ↔ IAST
> itself (`phonetics/slp1.py`).

Representing Sanskrit and Hindi phonetics accurately in the Roman alphabet requires standardized transliteration rather than informal English spellings. Informal phonetic spellings (like writing *Rama* or *Krishna*) blur critical distinctions between short and long vowels, aspirated and unaspirated consonants, and dental versus retroflex sounds.

## Standardized Transliteration Schemes

The **International Alphabet of Sanskrit Transliteration (IAST)** is the academic standard for representing Devanagari in Roman script. It maps every Devanagari character deterministically using diacritical marks:

* **Vowel length (macrons):** `a` (अ) vs. `ā` (आ), `i` (इ) vs. `ī` (ई), `u` (उ) vs. `ū` (ऊ) — e.g., **Rāma** (राम).
* **Retroflex vs. dental consonants (underdots):** `ṭ, ṭh, ḍ, ḍh, ṇ` (ट, ठ, ड, ढ, ण) vs. `t, th, d, dh, n` (त, थ, द, ध, न).
* **Sibilants and special marks:** `ś` (श), `ṣ` (ष), `s` (स), `ṃ` (anusvāra अं), and `ḥ` (visarga अः).
* **Aspiration:** Marked explicitly with `h`, distinguishing `k` (क) from `kh` (ख), and `p` (प) from `ph` (फ).

### ASCII Schemes for Typing Without Diacritics

When typing on a standard English keyboard without Unicode diacritics, ASCII-based schemes represent the same phonetic distinctions using capitalization or digraphs:

* **ITRANS:** Uses digraphs and capitals (e.g., `aa` for आ, `Sh` for ष, `~N` for ङ). Widely used for typing Hindi and Sanskrit.
* **Harvard-Kyoto (HK):** Uses single-case shifts for long vowels and retroflexes (e.g., `A` for आ, `T` for ट, `S` for ष).
* **SLP1 (Sanskrit Library Phonetic Basic):** Guarantees a strict one-character-per-phoneme ASCII mapping, making it ideal for computational linguistics and sorting.

### Sanskrit vs. Hindi Pronunciation Note

Script-to-script transliterators map the written Devanagari characters literally. In Sanskrit, every consonant without a virama (`्`) carries an inherent `a` vowel (`राम` → `rāma`). In spoken Hindi, however, **schwa deletion** often drops the final inherent `a` (`राम` → `rām`, `नमस्ते` → `namaste`). If you need spoken Hindi pronunciation rather than strict orthographic transliteration, you will need a Hindi-specific phonetic layer on top of standard transliteration.

## Python Package Comparison

| Package | Primary Focus | Supported Scripts & Schemes | Key Strength |
| --- | --- | --- | --- |
| [indic-transliteration](https://pypi.org/project/indic-transliteration/) (`sanscript`) | General Indic transliteration | Devanagari, Bengali, Telugu, Tamil, Kannada, Malayalam, Gujarati, Gurmukhi, Oriya; IAST, ITRANS, HK, SLP1, WX, Velthuis | Actively maintained; multi-script, CLI support, and customizable scheme maps |
| [devatrans](https://pypi.org/project/devatrans/) | Sanskrit Devanagari | Devanagari ↔ IAST, ITRANS, Harvard-Kyoto, Velthuis | Simple API for both sentence strings and `.txt` file conversion |
| [iithlp](https://pypi.org/project/iithlp/) | Lossless Indic-to-Roman | 9 Indian scripts (including Devanagari, Tamil, Telugu, Kannada) ↔ IITHLP Roman | Strict one-to-one character mapping for guaranteed round-trip reversibility |

## Python Implementation Examples

### 1. Sanscript (`indic-transliteration`)

Best for production projects, multi-script conversion, and switching between IAST and ASCII schemes like ITRANS or Harvard-Kyoto.

```bash
pip install indic-transliteration

```

```python
from indic_transliteration import sanscript
from indic_transliteration.sanscript import transliterate

text = "स्थिरसुखमासनम्"

# Devanagari to IAST (academic standard with diacritics)
iast_text = transliterate(text, sanscript.DEVANAGARI, sanscript.IAST)
print(iast_text)  # sthirasukhamāsanam

# Devanagari to ITRANS (ASCII-friendly)
itrans_text = transliterate("नमस्ते, आप कैसे हैं?", sanscript.DEVANAGARI, sanscript.ITRANS)
print(itrans_text)  # namaste, aapa kaise haiM? (varies slightly by scheme rules)

# Convert ASCII Harvard-Kyoto back to Devanagari or IAST
deva_from_hk = transliterate("rAmAyaNa", sanscript.HK, sanscript.DEVANAGARI)
iast_from_hk = transliterate("rAmAyaNa", sanscript.HK, sanscript.IAST)
print(deva_from_hk)  # रामायण
print(iast_from_hk)  # rāmāyaṇa

```

`indic-transliteration` also installs a `sanscript` command-line tool for quick terminal conversions:

```bash
sanscript --from hk --to iast "rAmAyaNa"

```

### 2. Devatrans

Useful for lightweight Sanskrit workflows where you only need Devanagari, IAST, ITRANS, Harvard-Kyoto (`hk`), or Velthuis (`velthuis`).

```bash
pip install devatrans

```

```python
from devatrans import DevaTrans

dt = DevaTrans()

# Devanagari to Harvard-Kyoto
hk_text = dt.transliterate(input_type="sen", to_convention="hk", sentence="नारायणं")
print(hk_text)  # nArAyaNaM

# Back-transliterate Harvard-Kyoto to Devanagari
deva_text = dt.back_transliterate(input_type="sen", from_convention="hk", sentence="nArAyaNaM")
print(deva_text)  # नारायणं

# Transliterate an entire .txt file to IAST
dt.transliterate(
    input_type="file",
    to_convention="iast",
    inp_file_path="input_sanskrit.txt",
    op_file_path="output_iast.txt",
)

```

### 3. IITHLP

Developed by the Department of Heritage Science and Technology at IIT Hyderabad, `iithlp` uses a custom Romanized scheme (not IAST) where every Indic character maps to exactly one Roman character with diacritics, ensuring lossless round-trip conversion.

```bash
pip install iithlp

```

```python
from iithlp import IITHLP, to_roman, to_script

# Convert Devanagari to strict one-to-one Roman representation
roman_text = to_roman("नमस्ते दुनिया")
print(roman_text)  # nmsⁿté dúníyā́

# Convert back to Devanagari losslessly
deva_text = to_script(roman_text, script="devanagari")
print(deva_text)  # नमस्ते दुनिया

# Automatic script detection
transliterator = IITHLP()
print(transliterator.detect_script("ಕನ್ನಡ"))  # kannada

```

## Typing Phonetic English for Devanagari

If your goal is typing Hindi or Sanskrit in English letters and getting Devanagari output interactively:

* **Programmatic input:** Accept user input in **ITRANS** or **Harvard-Kyoto** and convert it on the fly with `sanscript.transliterate(user_input, sanscript.ITRANS, sanscript.DEVANAGARI)`.
* **Desktop and browser typing:** Built-in OS phonetic keyboards (such as Windows Hindi Phonetic or macOS Devanagari - QWERTY) and browser-based IMEs like Google Input Tools let you type phonetic English (`namaste`) and select the matching Devanagari word (`नमस्ते`) directly.