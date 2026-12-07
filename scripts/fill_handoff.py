#!/usr/bin/env python3
"""Fill templates/handoff.json from measured ffprobe metadata (Python 3.11+, stdlib only).

The measurement itself is a pure function so it can be tested without ffprobe:

    from fill_handoff import parse_ffprobe_json
    parse_ffprobe_json('{"streams": [...], "format": {...}}')

Unmeasured values stay null. A successful run records metadata only; the
visual, audio and approval checks in the handoff remain false until a person
verifies them.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_TEMPLATE = ROOT / "templates" / "handoff.json"
UNKNOWN_VALUES = {"", "unknown", "n/a", "none", "reserved", "unspecified"}


def _mapping(payload):
    """Accept ffprobe JSON as text, bytes or an already parsed mapping."""
    if isinstance(payload, dict):
        return payload
    if isinstance(payload, (bytes, bytearray)):
        payload = payload.decode("utf-8-sig", errors="replace")
    if isinstance(payload, str):
        if not payload.strip():
            raise ValueError("ffprobe output is empty")
        try:
            parsed = json.loads(payload)
        except json.JSONDecodeError as exc:
            raise ValueError(f"ffprobe output is not valid JSON: {exc}") from exc
        if not isinstance(parsed, dict):
            raise ValueError("ffprobe output must be a JSON object")
        return parsed
    raise ValueError("ffprobe output must be JSON text, bytes or a mapping")


def _positive_int(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, str) and value.strip().isdigit():
        value = int(value.strip())
    if isinstance(value, int) and value > 0:
        return value
    return None


def _positive_float(value):
    if isinstance(value, bool) or value is None:
        return None
    try:
        number = float(str(value).strip())
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number) or number <= 0:
        return None
    return round(number, 3)


def _text(value):
    if not isinstance(value, str):
        return None
    value = value.strip()
    return None if value.lower() in UNKNOWN_VALUES else value


def parse_rational(value):
    """Return a frame rate as an unreduced numerator/denominator pair."""
    if not isinstance(value, str) or "/" not in value:
        return None
    numerator, _, denominator = value.partition("/")
    try:
        top, bottom = int(numerator), int(denominator)
    except ValueError:
        return None
    if top <= 0 or bottom <= 0:
        return None
    return {"numerator": top, "denominator": bottom}


def parse_ffprobe_json(payload):
    """Extract resolution, frame rate, duration, colour space and audio rate.

    Missing or unusable fields become None so they are never reported as
    verified. The frame rate prefers an average rate and falls back to the
    real (container) rate.
    """
    data = _mapping(payload)
    streams = data.get("streams") or []
    if not isinstance(streams, list):
        raise ValueError("ffprobe 'streams' must be a list")
    streams = [stream for stream in streams if isinstance(stream, dict)]
    video = next((stream for stream in streams if stream.get("codec_type") == "video"), None)
    audio = next((stream for stream in streams if stream.get("codec_type") == "audio"), None)
    container = data.get("format") if isinstance(data.get("format"), dict) else {}
    fps = None
    if video:
        for key in ("avg_frame_rate", "r_frame_rate"):
            fps = parse_rational(video.get(key))
            if fps:
                break
    duration = None
    for candidate in (container.get("duration"),
                      video.get("duration") if video else None,
                      audio.get("duration") if audio else None):
        duration = _positive_float(candidate)
        if duration is not None:
            break
    return {
        "width": _positive_int(video.get("width")) if video else None,
        "height": _positive_int(video.get("height")) if video else None,
        "fps": fps,
        "duration_seconds": duration,
        "color_space": _text(video.get("color_space")) if video else None,
        "audio_sample_rate": _positive_int(audio.get("sample_rate")) if audio else None,
    }


def load_template(path=None):
    """Read the handoff template, falling back to an empty document."""
    path = Path(path or DEFAULT_TEMPLATE)
    if not path.is_file():
        return {}
    try:
        template = json.loads(path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Handoff template is not valid JSON: {path}: {exc}") from exc
    if not isinstance(template, dict):
        raise ValueError(f"Handoff template must be a JSON object: {path}")
    return template


def assemble(measured, template=None, project_slug=None):
    """Merge measured values over a template copy; other fields stay untouched."""
    handoff = json.loads(json.dumps(template if isinstance(template, dict) else {}))
    handoff.update(measured)
    if project_slug:
        handoff["project_slug"] = project_slug
    return handoff


def build_handoff(payload, template=None, project_slug=None):
    """Parse ffprobe output and fill a handoff document from it."""
    return assemble(parse_ffprobe_json(payload), template, project_slug)


def probe_media(media, ffprobe=None):
    """Return raw ffprobe JSON text for one local media file."""
    media = Path(media)
    if not media.is_file():
        raise ValueError(f"Media file not found: {media}")
    executable = ffprobe or shutil.which("ffprobe") or shutil.which("ffprobe.exe")
    if not executable:
        raise ValueError("ffprobe was not found on PATH; install FFmpeg or pass --ffprobe")
    completed = subprocess.run(
        [executable, "-v", "error", "-print_format", "json", "-show_streams", "-show_format", str(media)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "").strip().splitlines()
        raise ValueError("ffprobe failed: " + (detail[-1] if detail else f"exit {completed.returncode}"))
    return completed.stdout


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--probe", type=Path, help="Saved ffprobe JSON produced with -print_format json")
    source.add_argument("--media", type=Path, help="Media file to measure with a local ffprobe")
    parser.add_argument("--template", type=Path, default=DEFAULT_TEMPLATE, help="Handoff JSON to start from")
    parser.add_argument("--slug", help="Project slug to record in project_slug")
    parser.add_argument("--output", type=Path, help="Write the filled handoff here instead of stdout")
    parser.add_argument("--ffprobe", help="Path to ffprobe when it is not on PATH")
    args = parser.parse_args(argv)
    try:
        if args.probe:
            payload = args.probe.read_text(encoding="utf-8-sig")
        else:
            payload = probe_media(args.media, args.ffprobe)
        handoff = build_handoff(payload, load_template(args.template), args.slug)
        text = json.dumps(handoff, ensure_ascii=False, indent=2) + "\n"
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(text, encoding="utf-8")
            measured = parse_ffprobe_json(payload)
            print(json.dumps({"handoff": str(args.output),
                              "measured": sorted(key for key, value in measured.items()
                                                 if value not in (None, {}, []))}, ensure_ascii=False, indent=2))
        else:
            print(text, end="")
        return 0
    except (ValueError, OSError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    sys.exit(main())
