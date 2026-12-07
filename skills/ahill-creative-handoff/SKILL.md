---
name: ahill-creative-handoff
description: Plan and verify editable design, motion and audio handoffs across Adobe applications. Use for multi-app creative deliverables, not simple text or code-only tasks.
---

# Creative handoffs

Create a clean folder scaffold when needed:

    python "{{TOOLKIT_ROOT}}/toolkit.py" new-project "<output-directory>"

Use the existing project structure if one already exists. Read its brief and
confirm the required aspect ratio, frame rate, duration and output formats from
available source information. Fill handoff.json with measured values; unresolved
values stay null and must not be presented as verified.

Use Bridge for source organization, Lightroom for photo adjustments, Photoshop
for raster/layered artwork, Illustrator for vectors, After Effects for motion,
Premiere for final assembly, Audition for audio and Media Encoder for exports
when those apps and routes are available. App presence does not establish MCP
support; use a supported tool or disclose a manual step.

Separate independently animated elements into layers. Use alpha-capable formats
for transparent graphics. Preserve a layered/editable master and a review copy.
Compare reference and output by reading actual rendered images and frames.
Check text legibility, audio timing and export metadata. Listen to audio when
available; numeric loudness measurements are not a listening review.

Apply design/typography/motion skills only when their scope fits the deliverable.
Record source attribution and asset licensing in the project brief.

## Workflow recipes

Paths below assume `{{TOOLKIT_ROOT}}`; in a standalone skill folder the same
files sit in the same folder tree as `SKILL.md`, so `{{TOOLKIT_ROOT}}` resolves
to `.`.

### 1. Measure the source and fill handoff.json

    ffprobe -v error -print_format json -show_streams -show_format "<source>.mp4" > /tmp/probe.json
    python "{{TOOLKIT_ROOT}}/scripts/fill_handoff.py" --probe /tmp/probe.json \
        --template "{{TOOLKIT_ROOT}}/templates/handoff.json" \
        --slug sample-shorts-vlog --output handoff.json

`--media "<source>.mp4"` runs ffprobe directly when it is on PATH. The helper
records width, height, rational frame rate, duration, colour space and audio
sample rate, and leaves anything it could not measure as `null`. It never sets
`verification` to true: visual, audio and approval checks stay false until a
person performs them. Compare the output against the brief before trusting it;
rotation metadata or an odd container can leave resolution unset.

### 2. PSD -> AE -> Premiere asset checklist

| Stage | Keep | Check before handing on |
|---|---|---|
| Photoshop | layered PSD, named groups | layer bounds and text are editable, no flattened master, preview exported |
| After Effects | AEP plus linked footage | comp size and fps match handoff.json, alpha channel present when required, still frame rendered |
| Premiere | PRPROJ with the duplicated sequence | sequence settings match fps/resolution, no offline media, captions/markers present |
| Delivery | review MP4 + editable master | duration and audio sample rate match handoff.json, export played once after approval |

### 3. Handoff review pass

1. Open the review export and read it (do not infer quality from the render log).
2. Check text legibility at the target size, safe areas for vertical crops, and
   audio balance by listening.
3. Fill `verification` only for what was actually performed, with the file
   name and date.
4. List unresolved items as `null` fields or open questions; do not present an
   unmeasured value as verified.

### 4. Sample files

`{{TOOLKIT_ROOT}}/templates/examples/shorts-vlog-brief.md` and
`shorts-vlog-handoff.json` show a filled pair with synthetic values only.
Copy them into a new project and replace every value.
