"""the same sorter without the window.

    python3 FrankenSorter.py --source ~/Downloads        # preview, moves nothing
    python3 FrankenSorter.py --apply                     # do the last preview
    python3 FrankenSorter.py --undo                      # put it all back
"""
import argparse
import os
import sys

import sorter_core as core

DEFAULT_DEST = os.path.expanduser("~/Desktop/Franken_Sorted")


def main():
    parser = argparse.ArgumentParser(
        prog="FrankenSorter.py",
        description="Sort a folder with a local model. Previews by default, only --apply moves files.",
    )
    what = parser.add_mutually_exclusive_group(required=True)
    what.add_argument("--source", metavar="FOLDER", help="preview sorting this folder, moves nothing")
    what.add_argument("--apply", metavar="PLAN", nargs="?", const=core.LAST_PLAN_PATH,
                      help="move files exactly as a saved plan says (default: the last preview)")
    what.add_argument("--undo", action="store_true", help="put back everything from the last sort")
    parser.add_argument("--dest", metavar="FOLDER", default=DEFAULT_DEST, help=f"default: {DEFAULT_DEST}")
    parser.add_argument("--plan", metavar="FILE", default=core.LAST_PLAN_PATH, help="where to save the preview")
    parser.add_argument("--model", help="use this ollama model instead of the one in the config")
    parser.add_argument("--keep-names", action="store_true", help="move files without renaming them")
    parser.add_argument("--limit", type=int, metavar="N", help="only look at the first N files")
    args = parser.parse_args()

    try:
        if args.undo:
            restored, failed = core.undo_last()
            print(f"Put back {restored} files." + (f" {failed} couldn't go back." if failed else ""))
            return 1 if failed else 0

        if args.apply:
            moved, skipped = core.apply_plan(core.load_plan(os.path.expanduser(args.apply)))
            print(f"Moved {moved} files, skipped {skipped}. Changed your mind? --undo")
            return 0

        source = os.path.expanduser(args.source)
        if not os.path.isdir(source):
            parser.error(f"{source} isn't a folder")
        config = core.load_config()
        if args.model:
            config["model"] = args.model
        if args.keep_names:
            config["rename"] = "never"
        plan = core.build_plan(source, os.path.expanduser(args.dest), config,
                               log=lambda m: print(m, file=sys.stderr), limit=args.limit)
        plan_path = os.path.expanduser(args.plan)
        core.write_json(plan_path, plan)
        print(core.format_plan(plan))
        print(f"Plan saved to {plan_path}. Happy with it? --apply")
        return 0
    except core.SorterError as e:
        print(e, file=sys.stderr)
        return 1
