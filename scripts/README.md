# VTT speaker-attribution pipeline

Turns a raw auto-generated YouTube `.vtt` (no speaker labels, no punctuation,
transcription typos) into a cleaned `.vtt` with `<v Speaker Name>` voice tags,
while preserving the original cue timing exactly — so it can be reloaded into
video-playing software.

This is the same process used to produce `irc6creOFGs.cleaned.vtt` from
`irc6creOFGs.original.vtt` in this repo.

The mechanical steps (parsing, chunking, validating, reassembling) are
scripted in `vtt_pipeline.py`. The speaker-identification and text-cleanup
step is **not** mechanical — it requires reading the transcript for context
(who's talking, when they hand off, audience names) — so that step is done
by an LLM agent, one per chunk. In a Claude Code session that means: read
through the full transcript once yourself, then dispatch one agent per chunk
in parallel.

## Workflow

1. **Parse** the raw source into `cues.json`:
   ```
   python3 vtt_pipeline.py parse original.vtt --out work/cues.json
   ```

2. **Read the whole transcript** (e.g. via `Read` on a flattened `[index] text`
   dump, or just the raw file) to build a mental map of: who the speakers are,
   where the major speaker turns start/end, and any named audience members.
   This context is what makes per-chunk attribution possible — an agent
   working on cues 400-500 in isolation can't infer who "he" refers to
   without it.

3. **Chunk** `cues.json` into N pieces, each with a few cues of surrounding
   context so an agent can orient itself without needing the whole
   transcript:
   ```
   python3 vtt_pipeline.py chunk work/cues.json --chunks 6 --out-dir work/
   ```
   Produces `work/chunk1.txt` .. `work/chunkN.txt`. Lines marked `>>>` are the
   chunk's assigned cues (must be fully covered in the output); unmarked lines
   are read-only context and should not appear in the chunk's output.

   Pick `--chunks` so each chunk is roughly 100-150 cues — small enough for
   an agent to track speaker context accurately, large enough to keep the
   number of dispatches manageable. `--context` (default 3) controls how many
   cues of before/after context are included.

4. **Dispatch one agent per chunk, in parallel**, using the prompt template in
   `prompt_template.md`. Fill in the bracketed sections with:
   - the chunk file path and cue range
   - the known speaker list and how to recognize each one
   - a narrative walkthrough of what happens in that chunk's cue range (who
     hands off to whom, where audience questions land, any known
     transcription garbles worth pre-empting)

   Each agent should write its cleaned output to `work/clean_chunkN.vtt`
   (see the template for the exact block format — one `<v Speaker>text</v>`
   segment per speaker turn within a cue, multiple segments per cue allowed
   when the cue spans a speaker change).

5. **Assemble and validate**:
   ```
   python3 vtt_pipeline.py assemble work/cues.json work/ --out cleaned.vtt
   ```
   This checks: every original cue index is present exactly once, no
   timestamps were altered, no cue text is empty, and `<v>`/`</v>` tags are
   balanced. It refuses to write the output if problems are found unless you
   pass `--force` (useful for inspecting what's wrong first).

6. **Spot-check**: read a few sections of the assembled file against the
   original — opening, a rapid cross-talk stretch, an audience Q&A turn, the
   closing — to confirm attribution reads naturally. Dense overlapping
   cross-talk (protester interruptions, both debaters talking over each
   other) is the part most likely to have an agent's best-effort guess at
   exact word-level speaker boundaries; flag those in your own summary to the
   user rather than presenting them as certain.

## Notes

- `vtt_pipeline.py` never touches cue timestamps — it only ever
  rewrites the *text* of a cue. That's what makes the output safe to load
  back into a video player in sync with the source video.
- The chunk boundaries are index-based and even (ceil(total/chunks) per
  chunk), not aligned to speaker turns — agents are expected to handle a
  chunk boundary falling mid-sentence using the context lines provided.
- `assemble` normalizes each cue's text to a single line (joining any
  multi-line `<v>` segments with a space) regardless of how the agent
  formatted its chunk file — both single-line and one-`<v>`-per-line chunk
  output are accepted.
