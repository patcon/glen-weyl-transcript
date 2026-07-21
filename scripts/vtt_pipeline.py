#!/usr/bin/env python3
"""
Pipeline for turning a raw auto-generated YouTube VTT transcript into a
cleaned, speaker-attributed VTT — reproduces the workflow used to produce
irc6creOFGs.cleaned.vtt from irc6creOFGs.original.vtt.

The actual speaker-identification and text cleanup requires human/LLM
judgment (an agent reading the transcript in context), so this script does
NOT do that part. It automates the mechanical steps around it:

  1. parse    — turn a raw .vtt into cues.json (one record per cue)
  2. chunk    — split cues.json into N context-annotated chunk files, each
                ready to hand to an agent/LLM for cleanup + <v Speaker> tagging
  3. assemble — validate the agent-produced clean_chunk*.vtt files (cue count,
                unchanged timestamps, no gaps/dupes/empties/unbalanced tags)
                and concatenate them into the final cleaned .vtt

Typical usage (see README.md in this folder for the full workflow):

    python3 vtt_pipeline.py parse original.vtt --out work/cues.json
    python3 vtt_pipeline.py chunk work/cues.json --chunks 6 --out-dir work/
    # ... hand work/chunk1.txt..chunk6.txt to an agent per the prompt
    #     template in prompt_template.md, save results as
    #     work/clean_chunk1.vtt..clean_chunk6.vtt ...
    python3 vtt_pipeline.py assemble work/cues.json work/ --out cleaned.vtt
"""
import argparse
import json
import re
import sys
from pathlib import Path


def parse_vtt(path: Path) -> list[dict]:
    content = path.read_text(encoding="utf-8")
    blocks = content.split("\n\n")
    cues = []
    for b in blocks:
        lines = [l for l in b.strip().split("\n") if l.strip() != ""]
        if not lines or lines[0].strip().upper().startswith("WEBVTT"):
            continue
        if len(lines) < 2:
            continue
        m = re.match(r"(\d+)", lines[0])
        if not m:
            continue
        idx = int(m.group(1))
        tm = re.match(r"([\d:.]+)\s*-->\s*([\d:.]+)", lines[1])
        if not tm:
            continue
        start, end = tm.group(1), tm.group(2)
        text = " ".join(lines[2:])
        cues.append({"index": idx, "start": start, "end": end, "text": text})
    return cues


def cmd_parse(args):
    cues = parse_vtt(Path(args.input))
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(cues, indent=1), encoding="utf-8")
    print(f"Parsed {len(cues)} cues -> {out}", file=sys.stderr)


def cmd_chunk(args):
    cues = json.loads(Path(args.cues).read_text(encoding="utf-8"))
    by_idx = {c["index"]: c for c in cues}
    n = len(cues)
    total_chunks = args.chunks
    per = -(-n // total_chunks)  # ceil division
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    indices = sorted(by_idx)
    boundaries = []
    for i in range(total_chunks):
        s = indices[i * per] if i * per < n else None
        e_pos = min((i + 1) * per, n) - 1
        e = indices[e_pos] if e_pos >= 0 else None
        if s is not None and e is not None:
            boundaries.append((s, e))

    for i, (s, e) in enumerate(boundaries, start=1):
        lo = max(indices[0], s - args.context)
        hi = min(indices[-1], e + args.context)
        lines = []
        for idx in range(lo, hi + 1):
            if idx not in by_idx:
                continue
            c = by_idx[idx]
            marker = ">>>" if s <= idx <= e else "   "
            lines.append(f"{marker}[{idx}] ({c['start']} --> {c['end']}) {c['text']}")
        path = out_dir / f"chunk{i}.txt"
        path.write_text("\n".join(lines), encoding="utf-8")
        print(f"chunk{i}.txt: cues {s}-{e} (+/-{args.context} context) -> {path}", file=sys.stderr)


def _read_clean_blocks(path: Path) -> dict[int, dict]:
    content = path.read_text(encoding="utf-8")
    out = {}
    for b in content.strip().split("\n\n"):
        lines = [l for l in b.split("\n") if l.strip() != ""]
        if not lines:
            continue
        m = re.match(r"(\d+)", lines[0])
        if not m:
            print(f"  WARNING: skipping malformed block in {path}: {lines[0]!r}", file=sys.stderr)
            continue
        idx = int(m.group(1))
        if len(lines) < 2:
            print(f"  WARNING: cue {idx} in {path} has no timestamp line", file=sys.stderr)
            continue
        tm = lines[1].strip()
        text = " ".join(lines[2:])
        out[idx] = {"time": tm, "text": text}
    return out


def cmd_assemble(args):
    cues = json.loads(Path(args.cues).read_text(encoding="utf-8"))
    orig_by_idx = {c["index"]: c for c in cues}
    chunk_dir = Path(args.chunk_dir)
    chunk_paths = sorted(
        chunk_dir.glob(args.pattern),
        key=lambda p: int(re.search(r"(\d+)", p.stem).group(1)),
    )
    if not chunk_paths:
        sys.exit(f"No files matching {args.pattern!r} found in {chunk_dir}")

    all_clean: dict[int, dict] = {}
    problems = []
    for p in chunk_paths:
        blocks = _read_clean_blocks(p)
        for idx, rec in blocks.items():
            if idx in all_clean:
                problems.append(f"duplicate cue {idx} (also in an earlier chunk, now in {p.name})")
            all_clean[idx] = rec

    expected = set(orig_by_idx)
    got = set(all_clean)
    missing = sorted(expected - got)
    extra = sorted(got - expected)
    if missing:
        problems.append(f"missing {len(missing)} cues: {missing[:20]}{' ...' if len(missing) > 20 else ''}")
    if extra:
        problems.append(f"{len(extra)} cue indices not in original: {extra[:20]}")

    for idx, rec in all_clean.items():
        o = orig_by_idx.get(idx)
        if o is None:
            continue
        expected_time = f"{o['start']} --> {o['end']}"
        if rec["time"] != expected_time:
            problems.append(f"cue {idx}: timestamp changed ({rec['time']!r} != {expected_time!r})")
        if not rec["text"].strip():
            problems.append(f"cue {idx}: empty text")
        opens = rec["text"].count("<v ")
        closes = rec["text"].count("</v>")
        if closes > opens:
            problems.append(f"cue {idx}: more </v> closes ({closes}) than <v> opens ({opens})")

    if problems:
        print(f"Validation found {len(problems)} problem(s):", file=sys.stderr)
        for msg in problems[:50]:
            print(f"  - {msg}", file=sys.stderr)
        if len(problems) > 50:
            print(f"  ... and {len(problems) - 50} more", file=sys.stderr)
        if not args.force:
            sys.exit("Aborting (pass --force to write the output anyway).")

    out_lines = ["WEBVTT", ""]
    for idx in sorted(all_clean):
        rec = all_clean[idx]
        out_lines.append(str(idx))
        out_lines.append(rec["time"])
        out_lines.append(rec["text"])
        out_lines.append("")
    final = "\n".join(out_lines).rstrip() + "\n"

    out_path = Path(args.out)
    out_path.write_text(final, encoding="utf-8")
    print(f"Wrote {len(all_clean)} cues -> {out_path}", file=sys.stderr)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_parse = sub.add_parser("parse", help="Parse a raw .vtt into cues.json")
    p_parse.add_argument("input", help="Path to raw source .vtt")
    p_parse.add_argument("--out", required=True, help="Path to write cues.json")
    p_parse.set_defaults(func=cmd_parse)

    p_chunk = sub.add_parser("chunk", help="Split cues.json into context-annotated chunk files for agent cleanup")
    p_chunk.add_argument("cues", help="Path to cues.json (from `parse`)")
    p_chunk.add_argument("--chunks", type=int, default=6, help="Number of chunks (default: 6)")
    p_chunk.add_argument("--context", type=int, default=3, help="Cues of context to include before/after each chunk (default: 3)")
    p_chunk.add_argument("--out-dir", required=True, help="Directory to write chunk1.txt..chunkN.txt")
    p_chunk.set_defaults(func=cmd_chunk)

    p_asm = sub.add_parser("assemble", help="Validate and concatenate agent-produced clean_chunk*.vtt files into the final cleaned .vtt")
    p_asm.add_argument("cues", help="Path to cues.json (from `parse`), used to validate timestamps/coverage")
    p_asm.add_argument("chunk_dir", help="Directory containing the cleaned chunk files")
    p_asm.add_argument("--pattern", default="clean_chunk*.vtt", help="Glob pattern for cleaned chunk files (default: clean_chunk*.vtt)")
    p_asm.add_argument("--out", required=True, help="Path to write the final assembled .vtt")
    p_asm.add_argument("--force", action="store_true", help="Write output even if validation finds problems")
    p_asm.set_defaults(func=cmd_assemble)

    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
