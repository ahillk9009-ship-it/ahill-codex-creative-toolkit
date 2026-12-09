---
name: ahill-adobe-editing
description: Edit or diagnose local Premiere Pro, After Effects and Photoshop workflows through installed MCP bridges. Use when editable Adobe projects or local app connectivity are required.
---

# Adobe editing

Setup and supported versions: {{TOOLKIT_ROOT}}/docs/ADOBE.md

Choose the application according to the requested deliverable. Discover the
installed tool names and schemas rather than assuming every listed tool is
available. Installation, panel pairing and a successful edit are different checks.

- Premiere: start with project information or verify_premiere_connection. A
  timeout can mean the app or panel is closed. Discover sequence and clip IDs
  before editing; refresh after structural changes. Shared UXP serializes
  individual commands across tasks, but editors must still coordinate sequences
  and multi-step edits. After a connection loss, inspect state before retrying
  a mutation; it may already have run.
- After Effects: open the installed ae-mcp panel, query ae_status, then load
  the server's ae-execution-guide before execution. The common ae-mcp port 11488
  and separate ae-cli port 8080 are independent bridges. One does not prove the
  other is ready.
- Photoshop: discover host, capabilities and state. Search/describe the exact
  command, execute its schema, and verify layers/state plus a preview. Pairing
  codes belong in the trusted local panel/dialog, never a report or repository.
  Experimental catalog entries are not established capabilities.

Keep editable originals and produce review exports. Do not open an unrelated
customer project just to test connectivity; use a disposable synthetic project.
Discover FFmpeg/ffprobe on PATH before deciding to install them.
For handoffs record resolution, rational frame rate, duration, alpha, color
space and audio sample rate. Preserve PSD layers and AEP/PRPROJ deliverables.
Do not claim playback, audibility or visual quality from accepted tool calls alone.

## Workflow recipes

Each recipe is a sequence of checks, not a promise that every tool exists.
Discover tool names and schemas first, and stop at the first step that the host
cannot confirm.

### 1. Premiere: duplicate sequence -> review pass -> export

1. Read project information and the sequence list; note the sequence ID you will
   edit and the IDs of surrounding clips.
2. Duplicate the approved sequence and edit only the duplicate. Keep the
   original as the reference cut.
3. Silence/marker pass: detect silences, then place markers instead of cutting
   blind. Refresh clip and marker IDs after markers are added.
4. Caption pass: create the caption track, set font/size/position once, then
   re-read the track after each structural change.
5. Export the review file to `08_exports/`, then verify the file on disk
   (size, duration via ffprobe). A successful export call is not playback.
6. Hand the review export and `handoff.json` to inspection (for example an
   installed `ahill-cutguard`-style check skill). Play the export, confirm
   captions and audio, and only then ask for approval.

### 2. After Effects: guide -> execute -> verify state

1. Open the installed ae-mcp panel and query `ae_status`; a listening port on
   11488 does not prove port 8080 (`ae-cli`) is ready.
2. Load the server's `ae-execution-guide` before the first execution.
3. Build in a copy of the project; keep element layers separate when they
   animate independently.
4. After each execution, read the composition/layer state back and render a
   still frame for a visual check.
5. For alpha deliverables use an alpha-capable codec and confirm the alpha
   channel in the rendered file, not just the output settings.

### 3. Photoshop: describe -> execute -> inspect layers

1. Discover host, capabilities and document state; describe the exact command
   and its schema before running it.
2. Work on a layered copy, keep groups named, and never flatten the master.
3. Verify by reading layer names/bounds back and exporting a preview to look at.
4. Save PSD unchanged in structure; hand off the layered PSD plus the preview.

### 4. Premiere: first-pass cut through an FCP7 XML round trip

Use this instead of a per-clip MCP `lift`/close-gap loop when the edit has
many cuts, silence removal or a large select. It works on the sequence
playlist only and finishes in seconds. It is a first-pass tool: FCP7 XML can
lose Motion Graphics (`.mogrt`), some Premiere effects and speed ramps, so run
it before effects and captions are applied. Finish those with the MCP recipes.

1. Export only the target sequence: `export_as_fcp_xml` through the
   installed `ahill_premiere` bridge (or File > Export > Final Cut Pro XML),
   and dismiss Premiere's Translation Report if it appears. Keep the exported
   file; it is the reference.
2. Read the sequence before changing it:

   ```bash
   python {{TOOLKIT_ROOT}}/scripts/premiere_xml_cut.py --inspect sequence.xml
   ```

   Check `rate` (`timebase`, `ntsc`), resolution, duration, track/clip counts
   and `risks`. A non-empty `motion_graphics`, `time_remap`, `effects` or
   `nested_sequences` list means the sequence is past the first-pass stage.
3. Turn silence detection or review notes into ranges. Seconds are rounded to
   the nearest whole frame; use `--unit frame` (or a JSON ranges file with
   `"unit": "frame"`) when the source is frame-accurate:

   ```bash
   python {{TOOLKIT_ROOT}}/scripts/premiere_xml_cut.py sequence.xml \
     --output sequence_cut.xml --cut-ranges "12.4-13.1,40.2-41.9" --dry-run
   ```

   `--keep-ranges` keeps only the listed selects; `--ranges-file` accepts
   `{"unit": "frame", "ranges": [[start, end]]}` or a `"keep"` list. Add
   `--unit frame` for `--cut-ranges`/`--keep-ranges` in frames.
4. Run the same command without `--dry-run`, then confirm the JSON summary:
   new duration, clip counts, `transitions.dropped` and `markers.dropped`.
   The original XML is never overwritten, and the sequence name gets `--suffix`
   (default `_cut`) so a re-import cannot replace the source sequence.
5. Import the new XML with `import_fcp_xml` (`mode=into_open_project`) or
   File > Import. Verify the `_cut` sequence exists, its duration matches, the
   media is online, and audio stays in sync at each cut.
6. Only then continue with effects, `.mogrt` captions, colour and the final
   export through the MCP recipes. Do not round-trip the sequence again after
   those are applied.

Rules that keep the round trip safe:

- A cut that crosses a variable-speed, freeze or reversed Time Remap clip is
  refused with the clip name; cut around it or finish that clip through MCP.
- Transitions and markers that fall inside a removed range are dropped and
  counted. A transition that only touches a cut boundary may also be dropped;
  re-create it in Premiere or the MCP pass.
- Ranges are computed in integer frames; video and audio tracks share one
  timeline map, so sync does not drift. Do not hand-edit `start`/`end` in the
  output XML afterwards.
- Import the output once. Importing the same `_cut` XML twice creates duplicate
  sequences in the open project.

### 5. Connection loss or timeout

1. Inspect project/sequence state before retrying any mutation; the edit may
   already have run.
2. Do not repeat an edit whose result is unknown. Record the request, the
   panel connection and the last confirmed state.
3. Report a blocked handoff instead of claiming the edit succeeded.
