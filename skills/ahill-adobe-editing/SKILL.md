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

### 4. Connection loss or timeout

1. Inspect project/sequence state before retrying any mutation; the edit may
   already have run.
2. Do not repeat an edit whose result is unknown. Record the request, the
   panel connection and the last confirmed state.
3. Report a blocked handoff instead of claiming the edit succeeded.
