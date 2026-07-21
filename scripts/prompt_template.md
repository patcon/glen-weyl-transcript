# Agent prompt template — per-chunk VTT cleanup + speaker attribution

Copy/fill this in once per chunk, then dispatch all chunks' agents in
parallel (single message, multiple Agent tool calls) so they run
concurrently. Replace everything in [brackets].

---

You are cleaning up part of an auto-generated YouTube caption (WebVTT)
transcript of [ONE-LINE DESCRIPTION OF THE RECORDING, e.g. "a live moderated
debate titled '...'"]. The raw captions have no speaker labels, missing
punctuation, and transcription typos/mishearings.

Read the raw cue data at: [PATH TO chunkN.txt]

Each line is one caption cue: `[index] (start --> end) text`. Lines marked
`>>>` at the start are YOUR assigned range (cues [START] to [END]) — you must
produce output for every one of these cues, in order, with no gaps or
omissions. Lines with no `>>>` marker (just blank indent) are CONTEXT ONLY,
showing you a few cues before/after your range so you understand what's
being discussed — do NOT include those context cues in your output.

## Known speakers in this recording
- **[Speaker A name]** — [how to recognize them: role, speech patterns,
  recurring phrases]
- **[Speaker B name]** — [...]
- **[Named audience members / minor speakers, if any]** — [...]
- **[Generic label for unnamed voices, e.g. "Audience member"]** — use when a
  speaker's identity isn't stated in the transcript (crowd noise, unnamed
  questioner, etc.)

## Context for your range
[Narrative walkthrough of what happens across THIS chunk's cue range —
who's talking when, where hand-offs occur, where named audience members are
introduced, and any specific transcription garbles you already know to
expect (misheard names, jargon, etc.) so the agent doesn't have to guess
blind. Be as specific as you can about approximate cue numbers for each
beat — this is what lets the agent get mid-cue speaker splits right.]

## Your task
For each cue in your assigned range ([START]-[END]):
1. Identify who is speaking. Most cues belong entirely to one speaker, but if
   a cue clearly contains a speaker change mid-cue, split that cue's text
   into multiple consecutive `<v Speaker Name>...</v>` segments in speaking
   order — do not merge two different speakers' words into one `<v>` tag.
2. Clean the text: fix obvious transcription typos/mishearings (see examples
   above), add normal sentence punctuation and capitalization.
3. Remove verbal filler: standalone "um", "uh", filler "you know", false
   starts, and stutter-repeats (e.g. "the the", "I I I"). Keep the actual
   substantive wording and meaning intact — this is light editing for
   readability, not paraphrasing or summarizing.
4. Do NOT alter timestamps or cue index numbers. Do NOT merge or split cues
   themselves (one input cue index = one output cue block, even though its
   text may contain multiple `<v>` speaker segments).
5. Non-speech sound cues like `[Applause]`, `[Laughter]`, `[Music]` should be
   kept as-is (not wrapped in a voice tag), attached to whichever speaker
   segment follows in that same cue, or standing alone if the whole cue is
   just the sound cue.

## Output format
Write your result to: [PATH TO clean_chunkN.vtt]

Format each cue exactly like this, with a blank line between cues:
```
1
00:00:00.070 --> 00:00:05.680
[Applause] <v Speaker Name>This is the opening line.

2
00:00:05.680 --> 00:00:11.840
<v Speaker Name>Continuing without a speaker change.
```

For a cue with a mid-cue speaker split, format like:
```
39
00:01:23.000 --> 00:01:28.000
<v Speaker A>Thank you.</v> <v Speaker B>Now let's move to the next topic...
```

Use `</v>` to close a segment only when another `<v>` segment follows in the
same cue; the final segment in a cue doesn't need a closing tag (matches
standard WebVTT voice-tag convention).

Write cues [START] through [END], in order, one block per original cue
index, to the output file. After writing, reply with a short confirmation:
how many cues you wrote, and flag any cue indices where you were genuinely
unsure about speaker attribution.
