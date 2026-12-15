"""topout-nudge: what a nudged reply (a reply with no tool call) held instead of a call, per arm.

Contract. Reads journals through topout/journals.py; writes nothing. Looks at a nudge's content only. Stdlib parsers,
strict: what does not parse is counted as malformed with its parser's error, and nothing is repaired, so the shape and
frequency of malformed markup can be seen before any looser reading is chosen.

Each nudge gets the first class that applies:
  native-xml    the call markup the model is shown: `<tool_call>` or `<function=`
  dsml          DSML call markup: `｜DSML｜`
  json-call     a JSON object whose `name` is a button's
  json-buttons  a JSON object with `buttons`
  json-other    JSON objects, none of the above
  json-bad      a `{` and no JSON object that parses (json.JSONDecoder.raw_decode)
  tag-verbs     markup that parses (xml.etree), every tag a button's name
  xml-other     markup that parses, other tags
  xml-bad       a `<` and markup that does not parse
  verb-list     every word a button's name
  prose         anything else

    uv run topout-nudge.py --arm NAME=PATH [--arm ...] [--examples N]
"""
from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from xml.etree import ElementTree

from topout import journals
from topout.calls import is_reply
from topout.prompt import BUTTONS

DELIMITERS = {"native-xml": ("<tool_call>", "<function="), "dsml": ("｜DSML｜",)}


def json_objects(text: str) -> tuple[list[dict], str | None]:
    """The JSON objects one after another from the first `{`, up to the first that does not parse, and its error."""
    dec, objs, i = json.JSONDecoder(), [], text.find("{")
    while i != -1:
        try:
            obj, i = dec.raw_decode(text, i)
        except json.JSONDecodeError as e:
            return objs, str(e)
        if isinstance(obj, dict):
            objs.append(obj)
        i = text.find("{", i)
    return objs, None


def classify(text: str) -> tuple[str, str | None]:
    """A nudge's class, and a detail: the parser's error, or for an -other class its keys or tags."""
    for cls, marks in DELIMITERS.items():
        if any(m in text for m in marks):
            return cls, None
    if "{" in text:
        objs, err = json_objects(text)
        if not objs:
            return "json-bad", err
        if any(o.get("name") in BUTTONS for o in objs):
            return "json-call", err
        if any("buttons" in o for o in objs):
            return "json-buttons", err
        return "json-other", err or "keys " + ",".join(sorted(set().union(*objs)))
    if "<" in text:
        try:
            root = ElementTree.fromstring(f"<r>{text[text.find('<'):text.rfind('>') + 1]}</r>")
        except ElementTree.ParseError as e:
            return "xml-bad", str(e)
        tags = {el.tag for el in root.iter()} - {"r"}
        if tags and tags <= BUTTONS.keys():
            return "tag-verbs", None
        return "xml-other", "tags " + ",".join(sorted(tags))
    words = [w.strip(".,;:()[]`*'\"").lower() for w in text.split()]
    return ("verb-list" if words and all(w in BUTTONS for w in words) else "prose"), None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--arm", action="append", required=True, metavar="NAME=PATH[,PATH...]")
    ap.add_argument("--examples", type=int, default=0, help="nudges to print per class")
    a = ap.parse_args()
    for name, paths in journals.arms(a.arm).items():
        replies, classes, errors, examples = 0, Counter(), defaultdict(Counter), defaultdict(list)
        for path in paths:
            for rec in journals.records(path):
                if not is_reply(rec):
                    continue
                replies += 1
                if rec.get("parse_error") != "no tool call":
                    continue
                text = (rec.get("content") or "").strip()
                cls, err = classify(text)
                classes[cls] += 1
                if err:
                    errors[cls][err.split(":")[0]] += 1     # an error without its position, or a signature
                if len(examples[cls]) < a.examples:
                    examples[cls].append(text)
        print(f"{name}: {replies} replies, {sum(classes.values())} nudged")
        for cls, n in classes.most_common():
            print(f"  {cls:13} {n:5}" + "".join(f"\n      {k}: {m}" for k, m in errors[cls].most_common()))
            for t in examples[cls]:
                print(f"      | {t[:200]!r}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
