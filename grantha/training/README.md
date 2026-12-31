# Training readers for Grantha print

Two readers learn the same lines: **Kraken** (shapes; writes Grantha) and **Bodhan AI's IndicBlockOCR** (a small vision-language
model; writes Devanagari). Where they differ, a person should look; that part is not written yet.

Not in this repository: scans, line images, the kraken_grantha base model (it has no licence) and Bodhan's model (Indic Open Model
License, access by form at huggingface.co/bodhan-ai/indic-ocr). `pack.py` puts them together in a git-ignored folder.

## Scores so far (Kraken, on a PC)

Characters right on pages kept out of training; full table in `data/scores.tsv`.

| Test pages | kraken_grantha unchanged | fine-tuned, 5 rounds | final, 46 rounds |
|---|---|---|---|
| Gangavataranam 8, 16, 24, 33, 40 | 57.4% | 93.5% | **95.6%** |
| Vratacudamani 80, 360, 364 | 54.6% | 88.3% | **91.6%** |
| Balakanda 1920, every tenth page | not tested | 88.6% | **89.2%** |

This model learned only from the 980 real lines of the first two books: no synthetic lines, none of the Balakanda.

**Not true accuracies.** The first two are measured against Claude's readings, which no editor has corrected. The third uses the
Gita Press text on lines the model could already match, and counts the edition's own differences as errors. No GPU run is in this table.

## The lines

| Script | Makes |
|---|---|
| `cut_lines.py` | lines of the two books from page images, with the readings in `books/*/reading/`; positions in `data/lines-*.json` |
| `cut_balakanda.py` | lines from the PDF of the 1920 Balakanda (archive.org 31761115161291) |
| `match_gold.py` | matches a model's reading of those lines to the Gita Press half-verses |
| `pick.py` | keeps the matches whose gold is safely what is printed (`data/bala.tsv`, `data/bala-test.tsv`) |
| `cut_pieces.py`, `join_pieces.py` | words and aksharas cut from the real print, joined into new lines |
| `synth.py` | gold texts in Grantha fonts, damaged; many with deliberate misprints or no sense |
| `pack.py` | the training folder; stops if a kept-out line has leaked into training |
| `dva_cha.py` | a separate test: can the gold tell द्व from च by the letters around? |

**The label is what is printed, misprints included.** Gold is never written over the print: `pick.py` mends only a lone letter that
this model is known to misread, and drops the line otherwise. An earlier, looser rule turned the printed सव्रील into सव्रीड.

`data/val.tsv` lists the lines that choose the best round. They and the test pages are never trained on.

## Training, inside the packed folder

### Setup

    python3 -m venv venv && . venv/bin/activate
    pip install "torch==2.14.*" --index-url https://download.pytorch.org/whl/cu130
    pip install kraken==7.3
    python -c "import torch; print(torch.cuda.is_available(), torch.cuda.get_device_name(0))"

Kraken 7.3 needs torch 2.14 or older, and Blackwell needs cu128 or newer; cu128 stops at torch 2.11, so use cu130.
It needs a recent NVIDIA driver: if the last line prints False, use cu128 with torch 2.11.

### Kraken

The machine is shared: look at `nvidia-smi` first and use one free GPU.

    nvidia-smi
    GPU=0 bash train_kraken.sh

It trains on all four sets, then once more on the real print only, and prints the scores on the kept-out pages.

### Bodhan

`indic-ocr/` is Bodhan's model, under the Indic Open Model License. Keep its environment apart from Kraken's:

    python3 -m venv venv-bodhan && . venv-bodhan/bin/activate
    pip install "torch==2.14.*" torchvision --index-url https://download.pytorch.org/whl/cu130
    pip install "transformers==5.27.1" accelerate pillow
    GPU=1 bash train_bodhan.sh

It checks itself on `val` every 250 steps, stops when that no longer improves, keeps the best model in
`bodhan-run/best`, then prints the scores on the kept-out pages. If the card runs out of memory, add `--batch 8`.
A short trial first: `GPU=1 bash train_bodhan.sh --steps 200 --every 100`.

Do not load the tokenizer with `AutoProcessor` alone: transformers 5.27.1 applies Qwen's rules to Bodhan's vocabulary
and loses Indic letters when encoding. `bodhan.py` reads Bodhan's own `tokenizer.json`, and stops if any answer
does not survive.
