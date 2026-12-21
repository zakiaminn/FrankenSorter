# FrankenSorter

**a local ai file sorter that reads your documents and files them away, all on your own machine**

![Python](https://img.shields.io/badge/Python-3.12-blue?style=for-the-badge&logo=python)
![Ollama](https://img.shields.io/badge/Local_AI-Ollama_Gemma_4-black?style=for-the-badge)
![CustomTkinter](https://img.shields.io/badge/GUI-CustomTkinter-00f0ff?style=for-the-badge)
<div align="center">
  <img src="assets/frankensorter-demo.gif" alt="FrankenSorter sorting a folder of documents" width="760">
</div>

point it at a folder full of random documents and it reads each one, works out which course, or which corner of your life, it belongs to, and files it into the right folder. nothing leaves your machine. no api key, no subscription, no upload.

a local language model (gemma 4 through ollama) reads each file and works out where it goes, and a regex layer overrides that call whenever a course code gives the answer away.

it shows you the whole plan before it moves anything, and it can put everything back.

## what makes it work

* **100% local.** the model runs on your own machine through ollama. no rate limits, no subscription, nothing gets uploaded.
* **preview first.** you get every move and rename up front, and nothing is touched until you say so. applying does exactly what the preview said, and skips anything that changed in between.
* **undo.** every move is written to a history file before it happens, so one click puts the last sort back, even if the app died halfway. it never overwrites a file in either direction.
* **knows your courses.** list your course codes in the config and `Lab 6.pdf` can land in `School/DBAS35248` because of what's in it, not what it's called.
* **regex overrides the model on the sure things.** a course code like `PROG23672` in the filename is school, full stop, whatever the model thought. a code printed inside a school document counts too, as long as it's the only one. junk like `IMG_1234`, `scan0042` and `July 2026` doesn't get to pass as a course.
* **the model can't go off-script.** it answers against a json schema where the folder is an enum built from your config, so it literally can't hand back a folder that doesn't exist. temperature's pinned to 0, so the same file sorts the same way every time.
* **reads real documents, and looks at pictures.** text from `.pdf`, `.docx`, `.pptx`, `.xlsx`, `.txt`, `.md` and `.csv`. screenshots, photos and scanned pdfs go to the model as images. zips and everything else go by filename. anything over 50mb goes by filename too, so the app never hangs.
* **only fixes names that need it.** `483920174655.pdf` gets a real name, `Lab 6.pdf` keeps the one it has. if the model never saw inside a file, it doesn't get to rename it either.
* **keeps copies together.** `notes.pdf` and `notes (1).pdf` with the same bytes always land in the same folder.
* **the ui never freezes.** the sorting runs on a background thread, and the stop button halts cleanly between files.

## setup

**1. install ollama and pull the model**

grab [ollama](https://ollama.com/), then:
```bash
ollama pull gemma4:e4b
```

**2. clone and install the deps**
```bash
git clone https://github.com/zakiaminn/FrankenSorter.git
cd FrankenSorter
pip install -r requirements.txt
```

**3. tell it about you**
```bash
cp config.example.json config.json
```
`config.json` is gitignored. put your course codes in `courses` (a name or a few topics next to each one really helps the model), and change `folders` to whatever subfolders you want. the text beside each folder is the hint the model gets, so naming your actual projects there works better than anything. `rename` is `unclear` by default, `all` tidies every name, `never` leaves them alone.

**4. run it**
```bash
python3 FrankenSorter.py
```

## without the window

```bash
python3 FrankenSorter.py --source ~/Downloads   # preview, moves nothing
python3 FrankenSorter.py --apply                # do what the preview said
python3 FrankenSorter.py --undo                 # put it all back
```

`--dest` picks where sorted files go, `--keep-names` skips renaming, `--model` tries another model, `--limit 20` is good for a first taste. the plan and the undo history live in `~/.frankensorter`.

## picking the model

`bench_models.py` runs each model over your own labelled files, with the same prompt and schema the app uses. on an m1 pro with 16gb, over 50 real files:

| model | right folder | right category | sec / file | peak memory |
|---|---|---|---|---|
| **gemma4:e4b** | **90%** | **92%** | **3.0** | 12.3 gb |
| qwen3.5:9b | 88% | 90% | 5.4 | 15.0 gb |
| qwen2.5:7b | 76% | 86% | 4.5 | 7.4 gb |

qwen2.5 can't see images, so it loses the five pictures outright. on documents alone it's 89 / 87 / 84. it's still the one to use if you're short on memory. these are first-try scores, before the hints were tuned on the misses. the model is set in `config.json`, or with the `OLLAMA_MODEL` environment variable.

## how it works

1. **extract:** reads the first ~4000 characters of a file, or shrinks the image. enough to know what it is, small enough to not blow past the context window.
2. **decide:** hands that to the model with the schema and gets back one line on what the file is, a folder, and a suggested name. then the regex layer checks its work.
3. **plan:** every move goes into `plan.json`, with name clashes already numbered.
4. **move:** only when you say so, one file at a time, each one logged first.

it only looks at loose files. folders inside the source stay where they are.

`python3 -m unittest` covers the moving, the undoing and the course codes, no model needed.

## roadmap

* recursive scanning into subfolders
* spotting duplicates, since downloads folders are mostly `(1)`s

---

*built as a portfolio project. modern python, a bit of ui/ux, and a genuinely useful local-llm workflow.*
