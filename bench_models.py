"""which local model sorts best on this machine?

    python3 bench_models.py ~/some/test/files

runs every model over the same labelled files with the exact prompt and schema
the app uses, then scores them. nothing gets moved. the folder needs a
labels.json that says where each file should go, a list if more than one is fair:

    {"Lab 6.pdf": "School/DBAS35248", "bill.pdf": ["Finance/Receipts", "Finance/Statements"]}
"""
import argparse
import json
import os
import re
import subprocess
import threading
import time

import ollama

import sorter_core as core

CANDIDATES = ["qwen3.5:9b", "gemma4:e4b", "qwen2.5:7b"]


class MemoryWatch(threading.Thread):
    """peak size of the loaded model. ollama's own number counts the weights and
    context, footprint asks macos what the process really held at its worst."""

    def __init__(self, model):
        super().__init__(daemon=True)
        self.model, self.reported, self.footprint = model, 0, 0
        self.done = threading.Event()

    def run(self):
        while not self.done.wait(2):
            self.sample()

    def sample(self):
        try:
            for m in ollama.ps().models:
                if m.model == self.model:
                    self.reported = max(self.reported, m.size or 0)
            pids = subprocess.run(["pgrep", "-f", "ollama runner|llama-server"],
                                  capture_output=True, text=True).stdout.split()
            for pid in pids:
                out = subprocess.run(["footprint", pid], capture_output=True, text=True).stdout
                peak = re.search(r"phys_footprint_peak:\s*([\d.]+)\s*(KB|MB|GB)", out)
                if peak:
                    unit = {"KB": 1e3, "MB": 1e6, "GB": 1e9}[peak.group(2)]
                    self.footprint = max(self.footprint, float(peak.group(1)) * unit)
        except Exception:
            pass  # a missed sample isn't worth losing the run over


def unload_everything():
    for m in ollama.ps().models:
        ollama.generate(model=m.model, keep_alive=0)
    while ollama.ps().models:
        time.sleep(0.5)


def score_without_images(rows):
    """a model that can't see fails every photo, so show the documents on their own too."""
    docs = [r for r in rows if core.get_real_extension(r["file"]) not in core.IMAGE_EXTS]
    return sum(r["got"] in r["wanted"] for r in docs) / max(len(docs), 1)


def bench(model, folder, labels, config):
    unload_everything()
    config = {**config, "model": model}
    router = core.Router(config)
    watch = MemoryWatch(model)
    watch.start()

    start = time.time()
    router.ask("warmup.txt", "hello", None)  # keep load time out of the per-file number
    load = time.time() - start

    rows = []
    for filename, wanted in labels.items():
        wanted = [wanted] if isinstance(wanted, str) else wanted
        start = time.time()
        d = router.decide(os.path.join(folder, filename), filename)
        rows.append({
            "file": filename, "wanted": wanted, "got": d["folder"], "model_said": d["model_folder"],
            "name": d["name"], "about": d["about"], "seconds": round(time.time() - start, 2),
        })
        ok = "ok  " if d["folder"] in wanted else "MISS"
        print(f"  {ok} {rows[-1]['seconds']:5.1f}s  {filename[:52]:52} {d['folder']}", flush=True)
    watch.sample()
    watch.done.set()
    watch.join()

    n = len(rows)
    top = lambda f: (f or "").split("/")[0]
    return {
        "model": model, "vision": router.vision, "files": n,
        "accuracy": sum(r["got"] in r["wanted"] for r in rows) / n,
        "category_accuracy": sum(top(r["got"]) in map(top, r["wanted"]) for r in rows) / n,
        "model_alone": sum(r["model_said"] in r["wanted"] for r in rows) / n,
        "seconds_per_file": sum(r["seconds"] for r in rows) / n,
        "load_seconds": load,
        # some runners memory-map the weights and macos doesn't count those, so
        # the bigger of the two numbers is the honest one.
        "peak_gb": max(watch.reported, watch.footprint) / 1e9,
        "no_images": score_without_images(rows),
        "rows": rows,
    }


def main():
    parser = argparse.ArgumentParser(description="Compare local models on labelled files.")
    parser.add_argument("folder")
    parser.add_argument("--models", nargs="+", default=CANDIDATES)
    parser.add_argument("--labels", help="default: labels.json inside the folder")
    parser.add_argument("--out", help="write every answer to this json file")
    args = parser.parse_args()

    folder = os.path.expanduser(args.folder)
    labels_path = args.labels or os.path.join(folder, "labels.json")
    if not os.path.exists(labels_path):
        parser.error(f"no labels at {labels_path}, see the top of this file for the format")
    with open(labels_path, encoding="utf-8") as f:
        labels = json.load(f)

    results = []
    for model in args.models:
        print(f"\n{model}")
        try:
            results.append(bench(model, folder, labels, core.load_config()))
        except core.SorterError as e:
            print(f"  skipped: {e}")
        if args.out:
            core.write_json(args.out, results)

    print(f"\n{'model':14} {'folder':>7} {'category':>9} {'no regex':>9} {'no images':>10} {'s/file':>7} {'load s':>7} {'peak GB':>8}")
    for r in results:
        print(f"{r['model']:14} {r['accuracy']:7.0%} {r['category_accuracy']:9.0%} {r['model_alone']:9.0%} {r['no_images']:10.0%} "
              f"{r['seconds_per_file']:7.1f} {r['load_seconds']:7.1f} {r['peak_gb']:8.1f}")


if __name__ == "__main__":
    main()
