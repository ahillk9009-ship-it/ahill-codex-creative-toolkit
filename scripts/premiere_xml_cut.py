#!/usr/bin/env python3
"""First-pass cut and ripple for Premiere Pro FCP7 XML (xmeml v4/v5).

Export one sequence from Premiere Pro as Final Cut Pro XML, cut or keep time
ranges in whole frames, and import the result as a new sequence. The script
only rewrites the sequence playlist: media files, file ids and pathurl values
are copied unchanged, and the exported original is never overwritten.

This is a first-pass tool. Apply effects and Motion Graphics templates
(.mogrt) afterwards through the ahill_premiere UXP MCP bridge, because FCP7
XML cannot carry every Premiere-specific effect.
"""
from __future__ import annotations

import argparse
import copy
import json
import os
from pathlib import Path
import sys
import time
import xml.etree.ElementTree as ET

TIMED_TAGS = ("clipitem", "generatoritem")
VIDEO = "video"
AUDIO = "audio"
# Effects Premiere writes for every clip; they survive splitting unchanged.
INTRINSIC_EFFECTS = {
    "basic", "motion", "opacity", "timeremap", "volume",
    "audiolevels", "audiopan", "audiochannelvolume",
}
INTRINSIC_NAMES = {
    "basic motion", "motion", "opacity", "time remap", "volume",
    "audio levels", "audio pan", "audio channel volume",
}


class CutError(ValueError):
    """A problem the caller must resolve before any file is written."""


# ---------------------------------------------------------------------------
# XML helpers


def load_xml(path):
    parser = ET.XMLParser(target=ET.TreeBuilder(insert_comments=True))
    try:
        return ET.parse(str(path), parser=parser)
    except ET.ParseError as exc:
        raise CutError(f"Cannot parse XML: {exc}") from exc


def text_of(element, tag):
    if element is None:
        return None
    value = element.findtext(tag)
    return value.strip() if isinstance(value, str) else None


def int_of(element, tag, label, required=True):
    value = text_of(element, tag)
    if value in (None, ""):
        if required:
            raise CutError(f"Missing <{tag}> in {label}")
        return None
    try:
        return int(value)
    except ValueError as exc:
        raise CutError(f"Non-integer <{tag}> in {label}: {value!r}") from exc


def set_text(element, tag, value):
    node = element.find(tag)
    if node is None:
        node = ET.SubElement(element, tag)
    node.text = str(value)


def insert_text(element, tag, value, after):
    node = element.find(tag)
    if node is None:
        node = ET.Element(tag)
        position = 0
        for index, child in enumerate(list(element)):
            if child.tag in after:
                position = index + 1
        element.insert(position, node)
    node.text = str(value)


def parent_map(root):
    return {child: parent for parent in root.iter() for child in parent}


def clip_label(clip):
    name = text_of(clip, "name")
    identifier = clip.get("id") or "-"
    return f"{name} ({identifier})" if name else identifier


def ancestors(element, parents):
    current = parents.get(element)
    while current is not None:
        yield current
        current = parents.get(current)


def top_level_sequences(root):
    parents = parent_map(root)
    found = [root] if root.tag == "sequence" else []
    for candidate in root.iter("sequence"):
        chain = list(ancestors(candidate, parents))
        if any(node.tag == "clipitem" for node in chain):
            continue
        if any(node.tag == "sequence" for node in chain):
            continue
        found.append(candidate)
    # root itself is already collected when it is a sequence.
    unique = []
    for item in found:
        if not any(item is seen for seen in unique):
            unique.append(item)
    return unique


def sequence_names(sequences):
    labels = []
    for sequence in sequences:
        name = text_of(sequence, "name") or "(unnamed)"
        labels.append(f"{name} [{sequence.get('id', '-')}]")
    return ", ".join(labels)


def find_sequence(root, selector):
    sequences = top_level_sequences(root)
    if not sequences:
        raise CutError("No sequence found in this XML")
    if selector:
        for sequence in sequences:
            if selector in (text_of(sequence, "name"), sequence.get("id")):
                return sequence
        raise CutError(
            f"Sequence not found: {selector}. Available: {sequence_names(sequences)}"
        )
    if len(sequences) > 1:
        raise CutError(
            "Multiple sequences found; choose one with --sequence: "
            + sequence_names(sequences)
        )
    return sequences[0]


def read_rate(element, label):
    rate = element.find("rate") if element is not None else None
    if rate is None:
        return None
    timebase = int_of(rate, "timebase", label)
    ntsc_text = (text_of(rate, "ntsc") or "FALSE").upper()
    ntsc = ntsc_text in ("TRUE", "1", "YES")
    if timebase <= 0:
        raise CutError(f"Invalid <timebase> in {label}: {timebase}")
    fps = timebase * 1000.0 / 1001.0 if ntsc else float(timebase)
    return {"timebase": timebase, "ntsc": ntsc, "fps": fps}


def sequence_rate(sequence):
    rate = read_rate(sequence, "sequence")
    if rate is not None:
        return rate
    characteristics = sequence.find(
        "media/video/format/samplecharacteristics"
    )
    rate = read_rate(characteristics, "sequence video format")
    if rate is not None:
        return rate
    for track in media_tracks(sequence, VIDEO):
        for clip in timed_items(track):
            rate = read_rate(clip, f"clip {clip_label(clip)}")
            if rate is not None:
                return rate
    raise CutError("The sequence has no <rate>; export it again with Premiere Pro")


def media_tracks(sequence, kind):
    container = sequence.find(f"media/{kind}")
    if container is None:
        return []
    return container.findall("track")


def timed_items(track):
    return [child for child in track if child.tag in TIMED_TAGS]


def clip_range(clip):
    label = clip_label(clip)
    start = int_of(clip, "start", label)
    end = int_of(clip, "end", label)
    if end < start:
        raise CutError(f"<end> is before <start> in {label}")
    return start, end


def file_elements(root):
    """Map every known file id to the pathurl of its fullest definition."""
    paths = {}
    for file_element in root.iter("file"):
        pathurl = text_of(file_element, "pathurl")
        identifier = file_element.get("id")
        if pathurl and identifier:
            paths[identifier] = pathurl
    return paths


def capture_file_definitions(root):
    """Keep the fullest <file> definition per id before clips are rebuilt.

    A split clip duplicates its <file> element, and a removed first clip can
    take the only full definition with it. Both would leave duplicate ids or
    dangling file references in the output.
    """
    definitions = {}
    for file_element in root.iter("file"):
        identifier = file_element.get("id")
        if not identifier or len(file_element) == 0:
            continue
        if identifier not in definitions or len(file_element) > len(definitions[identifier][1]):
            definitions[identifier] = (
                {key: value for key, value in file_element.attrib.items() if key != "id"},
                [copy.deepcopy(child) for child in file_element],
            )
    return definitions


def normalize_file_definitions(root, definitions):
    """Leave exactly one full <file> definition per id and resolve the rest."""
    seen = set()
    for file_element in list(root.iter("file")):
        identifier = file_element.get("id")
        if not identifier:
            continue
        if len(file_element) > 0:
            if identifier in seen:
                for child in list(file_element):
                    file_element.remove(child)
                file_element.text = None
            else:
                seen.add(identifier)
        elif identifier not in seen and identifier in definitions:
            attributes, children = definitions[identifier]
            for key, value in attributes.items():
                if key not in file_element.attrib:
                    file_element.set(key, value)
            for child in children:
                file_element.append(copy.deepcopy(child))
            seen.add(identifier)


def effective_path(clip, paths):
    file_element = clip.find("file")
    if file_element is None:
        return None
    pathurl = text_of(file_element, "pathurl")
    if pathurl:
        return pathurl
    return paths.get(file_element.get("id"))


def effect_list(clip):
    effects = []
    for filter_element in clip.findall("filter"):
        effect = filter_element.find("effect")
        if effect is None:
            continue
        effects.append({
            "name": text_of(effect, "name") or "",
            "id": (text_of(effect, "effectid") or "").strip().lower(),
            "element": effect,
        })
    return effects


def time_remap(clip):
    """Return the Time Remap settings when the clip carries that filter."""
    for effect in effect_list(clip):
        if effect["id"] != "timeremap" and effect["name"].strip().lower() != "time remap":
            continue
        speed = 100.0
        reverse = False
        variable = False
        for parameter in effect["element"].findall("parameter"):
            parameter_id = (text_of(parameter, "parameterid") or "").strip().lower()
            value = (text_of(parameter, "value") or "").strip()
            if parameter_id == "speed":
                try:
                    speed = float(value)
                except ValueError:
                    pass
            elif parameter_id == "reverse":
                reverse = value.upper() in ("TRUE", "1", "YES")
            elif parameter_id == "variablespeed":
                if value.upper() in ("TRUE", "1", "YES"):
                    variable = True
                else:
                    try:
                        variable = variable or float(value) != 0
                    except ValueError:
                        pass
            if parameter.find("keyframe") is not None:
                variable = True
        if effect["element"].find(".//keyframe") is not None:
            variable = True
        return {"speed": speed, "reverse": reverse, "variable": variable}
    return None


def is_intrinsic(effect):
    return effect["id"] in INTRINSIC_EFFECTS or effect["name"].strip().lower() in INTRINSIC_NAMES


# ---------------------------------------------------------------------------
# Inspection


def inspect_sequence(path, selector=None):
    tree = load_xml(path)
    root = tree.getroot()
    sequence = find_sequence(root, selector)
    rate = sequence_rate(sequence)
    paths = file_elements(root)

    video_tracks = media_tracks(sequence, VIDEO)
    audio_tracks = media_tracks(sequence, AUDIO)
    video_clips = [clip for track in video_tracks for clip in timed_items(track)]
    audio_clips = [clip for track in audio_tracks for clip in timed_items(track)]

    duration = int_of(sequence, "duration", "sequence", required=False)
    if duration is None or duration <= 0:
        ends = [clip_range(clip)[1] for clip in video_clips + audio_clips]
        ends += [int_of(item, "end", "transition", required=False) or 0
                 for track in video_tracks + audio_tracks
                 for item in track.findall("transitionitem")]
        duration = max(ends) if ends else 0
    if duration <= 0:
        raise CutError("The sequence duration is unknown; export it again with Premiere Pro")

    characteristics = sequence.find("media/video/format/samplecharacteristics")
    width = int_of(characteristics, "width", "sequence video format", required=False)
    height = int_of(characteristics, "height", "sequence video format", required=False)
    sample_rate = int_of(
        sequence.find("media/audio/format/samplecharacteristics"),
        "samplerate", "sequence audio format", required=False,
    )

    risks = {
        "motion_graphics": [],
        "time_remap": [],
        "effects": [],
        "nested_sequences": [],
        "multicam": [],
        "adjustment_layers": [],
        "mixed_rates": [],
        "generators": 0,
        "transitions": 0,
        "offline_references": [],
    }
    warnings = []

    def warn(code, message, clip=None):
        entry = {"code": code, "message": message}
        if clip is not None:
            entry["clip"] = clip
        warnings.append(entry)

    for kind, clips in ((VIDEO, video_clips), (AUDIO, audio_clips)):
        for clip in clips:
            label = clip_label(clip)
            pathurl = effective_path(clip, paths) or ""
            file_element = clip.find("file")
            file_name = text_of(file_element, "name") if file_element is not None else ""
            media_source = text_of(file_element, "mediaSource") if file_element is not None else None
            names = " ".join(part for part in (text_of(clip, "name"), file_name, pathurl) if part).lower()
            tags = {element.tag.lower() for element in clip.iter()}
            if clip.tag == "generatoritem" or media_source:
                risks["generators"] += 1
            if (
                "graphic" in tags
                or "motiongraphicitem" in tags
                or ".mogrt" in names
                or any("graphic" in (effect["id"] + effect["name"].lower())
                       for effect in effect_list(clip))
            ):
                risks["motion_graphics"].append({"clip": label, "name": text_of(clip, "name")})
                warn("motion_graphics",
                     "Motion Graphics or graphic item; FCP7 XML cannot carry every "
                     "Essential Graphics parameter", label)
            if "adjustment layer" in names:
                risks["adjustment_layers"].append({"clip": label})
                warn("adjustment_layer",
                     "Adjustment layer; its effects may not survive an FCP7 XML round trip",
                     label)
            clip_rate = read_rate(clip, f"clip {label}")
            if clip_rate is not None and (
                clip_rate["timebase"] != rate["timebase"]
                or clip_rate["ntsc"] != rate["ntsc"]
            ):
                risks["mixed_rates"].append({
                    "clip": label,
                    "clip_rate": clip_rate,
                    "sequence_rate": rate,
                })
                warn("mixed_rate",
                     "Clip rate differs from the sequence rate; conform the footage or "
                     "verify sync after import", label)
            remap = time_remap(clip)
            if remap is not None:
                risks["time_remap"].append({
                    "clip": label,
                    "speed_percent": remap["speed"],
                    "reverse": remap["reverse"],
                    "variable": remap["variable"],
                })
                warn("time_remap",
                     "Speed change (Time Remap) detected"
                     + (", variable speed or keyframes" if remap["variable"] else ""),
                     label)
            for effect in effect_list(clip):
                if is_intrinsic(effect) or effect["id"] == "timeremap":
                    continue
                name = effect["name"] or effect["id"] or "(unnamed)"
                risks["effects"].append({"clip": label, "name": name})
                warn("effect",
                     f"Effect '{name}' may not survive an FCP7 XML round trip", label)
            if clip.find("sequence") is not None:
                risks["nested_sequences"].append({"clip": label})
                warn("nested_sequence",
                     "Nested sequence; effects inside it are not inspected", label)
            if any(element.tag == "multicam" for element in clip.iter()):
                risks["multicam"].append({"clip": label})
                warn("multicam", "Multicam clip; FCP7 XML may flatten its angle structure", label)
            if file_element is not None and not pathurl and not media_source \
                    and clip.tag != "generatoritem":
                risks["offline_references"].append({"clip": label})
                warn("offline_reference",
                     "No pathurl for this file reference; verify the media is online after import",
                     label)

    for track in video_tracks + audio_tracks:
        for transition in track.findall("transitionitem"):
            risks["transitions"] += 1
            name = text_of(transition, "name") or text_of(transition.find("effect"), "name") or "transition"
            warn("transition",
                 f"{name} at frames {text_of(transition, 'start')}-{text_of(transition, 'end')}; "
                 "a cut that crosses it drops the transition")

    roundtrip_risk = any(
        risks[key] for key in
        ("motion_graphics", "time_remap", "effects", "nested_sequences", "multicam", "adjustment_layers")
    )
    return {
        "ok": True,
        "mode": "inspect",
        "input": str(path),
        "sequence": {
            "id": sequence.get("id"),
            "name": text_of(sequence, "name"),
            "rate": rate,
            "duration_frames": duration,
            "duration_seconds": round(duration / rate["fps"], 6),
            "width": width,
            "height": height,
            "start_timecode": text_of(sequence.find("timecode"), "string"),
        },
        "video": {"tracks": len(video_tracks), "clips": len(video_clips)},
        "audio": {"tracks": len(audio_tracks), "clips": len(audio_clips),
                  "sample_rate": sample_rate},
        "markers": len(sequence.findall("marker")),
        "risks": risks,
        "roundtrip_risk": roundtrip_risk,
        "warnings": warnings,
    }


# ---------------------------------------------------------------------------
# Ranges


TRUE_VALUES = {"true", "1", "yes", "y", "on"}


def parse_position(value, unit, fps):
    if isinstance(value, bool):
        raise CutError(f"Invalid range value: {value!r}")
    if unit in ("frame", "frames"):
        if isinstance(value, str) and ":" in value:
            parts = value.split(":")
            try:
                numbers = [int(part) for part in parts]
            except ValueError as exc:
                raise CutError(f"Invalid frame timecode: {value!r}") from exc
            if len(numbers) == 3:
                hh, mm, ss = numbers
                return (hh * 3600 + mm * 60 + ss) * int(fps + 0.5)
            raise CutError(f"Use frames or HH:MM:SS for --unit frame: {value!r}")
        try:
            return int(str(value).strip())
        except ValueError as exc:
            raise CutError(f"Invalid frame value: {value!r}") from exc
    if isinstance(value, str) and ":" in value:
        parts = value.split(":")
        try:
            numbers = [float(part) for part in parts]
        except ValueError as exc:
            raise CutError(f"Invalid timecode: {value!r}") from exc
        if len(numbers) == 3:
            seconds = numbers[0] * 3600 + numbers[1] * 60 + numbers[2]
        elif len(numbers) == 2:
            seconds = numbers[0] * 60 + numbers[1]
        else:
            raise CutError(f"Use seconds, MM:SS or HH:MM:SS: {value!r}")
    else:
        try:
            seconds = float(value)
        except (TypeError, ValueError) as exc:
            raise CutError(f"Invalid seconds value: {value!r}") from exc
    if seconds < 0:
        raise CutError(f"Ranges must not be negative: {value!r}")
    return int(seconds * fps + 0.5)


def parse_range_items(items, unit, fps):
    if not isinstance(items, list):
        raise CutError("Ranges must be a JSON list")
    ranges = []
    for item in items:
        if isinstance(item, dict):
            if "start" not in item or "end" not in item:
                raise CutError(f"Range object needs start and end: {item!r}")
            first, second = item["start"], item["end"]
        elif isinstance(item, (list, tuple)) and len(item) == 2:
            first, second = item
        else:
            raise CutError(f"Range must be [start, end]: {item!r}")
        start = parse_position(first, unit, fps)
        end = parse_position(second, unit, fps)
        ranges.append((start, end))
    return ranges


def parse_range_text(text, unit, fps):
    stripped = text.strip()
    if stripped.startswith("["):
        try:
            items = json.loads(stripped)
        except json.JSONDecodeError as exc:
            raise CutError(f"Invalid range JSON: {exc}") from exc
        return parse_range_items(items, unit, fps)
    ranges = []
    for chunk in stripped.replace(";", ",").split(","):
        chunk = chunk.strip()
        if not chunk:
            continue
        if "-" not in chunk:
            raise CutError(f"Range needs start-end: {chunk!r}")
        first, second = chunk.split("-", 1)
        ranges.append((parse_position(first.strip(), unit, fps),
                       parse_position(second.strip(), unit, fps)))
    return ranges


def load_ranges_file(path):
    """Return (unit, items, kind); kind is "cut" or "keep"."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        raise CutError(f"Cannot read ranges file {path}: {exc}") from exc
    if isinstance(data, list):
        return "sec", data, "cut"
    if not isinstance(data, dict):
        raise CutError("Ranges file must contain a list or an object")
    unit = str(data.get("unit", "sec")).lower()
    if "ranges" in data:
        return unit, data["ranges"], "cut"
    if "cut" in data and "keep" not in data:
        return unit, data["cut"], "cut"
    if "keep" in data and "cut" not in data:
        return unit, data["keep"], "keep"
    raise CutError('Ranges file needs a "ranges", "cut" or "keep" list')


def check_unit(unit):
    if unit not in ("sec", "second", "seconds", "frame", "frames"):
        raise CutError(f"Unknown unit: {unit!r}; use sec or frame")


def clamp_merge(ranges, total, label):
    cleaned = []
    for start, end in ranges:
        start = max(0, min(total, start))
        end = max(0, min(total, end))
        if end > start:
            cleaned.append((start, end))
    if not cleaned:
        raise CutError(f"{label} contains no frames inside the sequence")
    cleaned.sort()
    merged = [list(cleaned[0])]
    for start, end in cleaned[1:]:
        if start <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    return [(start, end) for start, end in merged]


def normalize(range_list, unit, fps, total, label):
    check_unit(unit)
    return clamp_merge(parse_range_items(range_list, unit, fps), total, label)


def complement(ranges, total):
    kept = []
    cursor = 0
    for start, end in ranges:
        if start > cursor:
            kept.append((cursor, start))
        cursor = max(cursor, end)
    if cursor < total:
        kept.append((cursor, total))
    return kept


class FrameMap:
    """Map an original timeline frame to its position after ripple removal."""

    def __init__(self, segments):
        self.segments = segments
        self.offsets = []
        total = 0
        for start, end in segments:
            self.offsets.append(total)
            total += end - start
        self.total = total

    def locate(self, position):
        low, high = 0, len(self.segments) - 1
        while low <= high:
            middle = (low + high) // 2
            start, end = self.segments[middle]
            if position < start:
                high = middle - 1
            elif position > end:
                low = middle + 1
            else:
                return middle, self.offsets[middle] + (position - start)
        return None

    def point(self, position):
        found = self.locate(position)
        return found[1] if found is not None else None

    def pieces(self, start, end, total):
        start = max(0, start)
        end = min(total, end)
        for segment_start, segment_end in self.segments:
            piece_start = max(start, segment_start)
            piece_end = min(end, segment_end)
            if piece_end > piece_start:
                yield piece_start, piece_end


# ---------------------------------------------------------------------------
# Cutting


def rounded_div(numerator, denominator):
    if denominator == 0:
        return 0
    if denominator < 0:
        numerator, denominator = -numerator, -denominator
    if numerator >= 0:
        return (numerator + denominator // 2) // denominator
    return -((-numerator + denominator // 2) // denominator)


def source_frame_range(clip, piece_start, piece_end, start, end, remap):
    """Map a timeline piece to source in/out, honouring constant-speed retime."""
    label = clip_label(clip)
    old_in = int_of(clip, "in", label, required=False)
    old_out = int_of(clip, "out", label, required=False)
    if old_in is None:
        old_in = 0
    if old_out is None:
        old_out = old_in + (end - start)
    if end == start:
        return old_in, old_out
    if piece_start == start and piece_end == end:
        return old_in, old_out
    factor = 1.0
    if remap is not None:
        speed = remap["speed"]
        if remap["variable"] or remap["reverse"] or speed <= 0:
            raise CutError(
                "A cut boundary crosses a variable-speed, freeze or reversed Time Remap clip: "
                f"{label}. Cut around the clip, or apply this edit through ahill_premiere."
            )
        factor = speed / 100.0
    new_in = old_in + rounded_div(int((piece_start - start) * factor * 1000), 1000)
    new_out = old_in + rounded_div(int((piece_end - start) * factor * 1000), 1000)
    return new_in, new_out


def copy_piece(clip, piece_start, piece_end, new_start, new_end, new_in, new_out, new_id):
    piece = copy.deepcopy(clip)
    piece.set("id", new_id)
    insert_text(piece, "start", new_start, ())
    insert_text(piece, "end", new_end, ("start",))
    insert_text(piece, "in", new_in, ("end",))
    insert_text(piece, "out", new_out, ("in",))
    old_in = int_of(clip, "in", clip_label(clip), required=False) or 0
    old_out = int_of(clip, "out", clip_label(clip), required=False) or (old_in + piece_end - piece_start)
    tick_in = int_of(piece, "pproTicksIn", clip_label(clip), required=False)
    tick_out = int_of(piece, "pproTicksOut", clip_label(clip), required=False)
    if tick_in is not None and tick_out is not None and old_out != old_in:
        span = tick_out - tick_in
        source_span = old_out - old_in
        set_text(piece, "pproTicksIn",
                 tick_in + rounded_div((new_in - old_in) * span, source_span))
        set_text(piece, "pproTicksOut",
                 tick_in + rounded_div((new_out - old_in) * span, source_span))
    for link in list(piece.findall("link")):
        piece.remove(link)
    return piece


def replace_links(clip_element, members, group_number):
    old_indices = [index for index, child in enumerate(clip_element) if child.tag == "link"]
    insert_at = old_indices[0] if old_indices else None
    for index in reversed(old_indices):
        clip_element.remove(clip_element[index])
    blocks = []
    for member in members:
        link = ET.Element("link")
        ET.SubElement(link, "linkclipref").text = member["id"]
        ET.SubElement(link, "mediatype").text = member["media"]
        ET.SubElement(link, "trackindex").text = str(member["track"])
        ET.SubElement(link, "clipindex").text = str(member["clip_index"])
        ET.SubElement(link, "groupindex").text = str(group_number)
        blocks.append(link)
    if insert_at is None:
        insert_at = len(clip_element)
        for index, child in enumerate(clip_element):
            if child.tag in ("out", "file"):
                insert_at = index + 1
    for offset, block in enumerate(blocks):
        clip_element.insert(insert_at + offset, block)


def refresh_track(track, mapper, total, id_factory, records, kind,
                  track_index, issues):
    children = list(track)
    first_timed = None
    for index, child in enumerate(children):
        if child.tag in TIMED_TAGS:
            first_timed = index
            break
    if first_timed is None:
        return 0
    static_before = [child for child in children[:first_timed]
                     if child.tag != "transitionitem"]
    static_after = [child for child in children[first_timed:]
                    if child.tag not in TIMED_TAGS and child.tag != "transitionitem"]
    originals = [child for child in children if child.tag in TIMED_TAGS]
    transitions = [child for child in children if child.tag == "transitionitem"]

    pieces = []
    for order, original in enumerate(originals):
        start, end = clip_range(original)
        if end > total or start < 0:
            issues["clips_outside_duration"] += 1
        remap = time_remap(original)
        produced = 0
        for piece_start, piece_end in mapper.pieces(start, end, total):
            new_start = mapper.point(piece_start)
            new_in, new_out = source_frame_range(
                original, piece_start, piece_end, start, end, remap
            )
            clip_id = original.get("id") if produced == 0 else None
            if not clip_id:
                clip_id = id_factory["next"]()
            element = copy_piece(
                original, piece_start, piece_end, new_start,
                new_start + (piece_end - piece_start), new_in, new_out, clip_id,
            )
            pieces.append((new_start, order, produced, element, original))
            produced += 1

    pieces.sort(key=lambda item: (item[0], item[1], item[2]))
    for clip_index, (new_start, _, _, element, original) in enumerate(pieces, start=1):
        records.append({
            "id": element.get("id"),
            "element": element,
            "old_id": original.get("id"),
            "link_refs": [text_of(link, "linkclipref")
                          for link in original.findall("link")],
            "start": new_start,
            "end": int_of(element, "end", "piece"),
            "media": kind,
            "track": track_index,
            "clip_index": clip_index,
        })

    kept_transitions = []
    for transition in transitions:
        start = int_of(transition, "start", "transition", required=False)
        end = int_of(transition, "end", "transition", required=False)
        if start is None or end is None:
            issues["transitions_dropped"] += 1
            continue
        found_start = mapper.locate(start)
        found_end = mapper.locate(end)
        if found_start is None or found_end is None or found_start[0] != found_end[0]:
            issues["transitions_dropped"] += 1
            continue
        moved = copy.deepcopy(transition)
        insert_text(moved, "start", found_start[1], ())
        insert_text(moved, "end", found_end[1], ("start",))
        kept_transitions.append(moved)
    issues["transitions_kept"] += len(kept_transitions)

    track[:] = static_before + [item[3] for item in pieces] + kept_transitions + static_after
    return len(pieces)


def remap_markers(sequence, mapper, total, issues):
    kept = 0
    dropped = 0
    for marker in list(sequence.findall("marker")):
        position = int_of(marker, "in", "marker", required=False)
        if position is None:
            dropped += 1
            sequence.remove(marker)
            continue
        found = mapper.locate(position)
        if found is None:
            dropped += 1
            sequence.remove(marker)
            continue
        new_position = found[1]
        set_text(marker, "in", new_position)
        out = int_of(marker, "out", "marker", required=False)
        if out is not None and out >= 0:
            moved_out = mapper.point(out)
            set_text(marker, "out", moved_out if moved_out is not None else new_position)
        kept += 1
    issues["markers_kept"] = kept
    issues["markers_dropped"] = dropped


def rebuild_links(records, issue_counts):
    """Recreate A/V link groups with the new piece ids.

    Pieces are grouped only when they cover the same timeline range, so a
    dangling link is never written. Unmatched pieces stay unlinked but play at
    the correct position.
    """
    parent = {}

    def find(item):
        parent.setdefault(item, item)
        root = item
        while parent[root] != root:
            root = parent[root]
        while parent[item] != root:
            parent[item], item = root, parent[item]
        return root

    def union(first, second):
        first_root, second_root = find(first), find(second)
        if first_root != second_root:
            parent[second_root] = first_root

    by_old = {}
    for record in records:
        if record["old_id"]:
            by_old.setdefault(record["old_id"], []).append(record)
    for old_id in by_old:
        find(old_id)
    for old_id, group in by_old.items():
        for record in group:
            for reference in record["link_refs"]:
                if reference in by_old:
                    union(old_id, reference)

    components = {}
    for old_id in by_old:
        components.setdefault(find(old_id), []).append(old_id)
    groups = {}
    for root, old_ids in components.items():
        if len(old_ids) < 2:
            continue
        for old_id in old_ids:
            groups.setdefault(root, []).extend(by_old[old_id])

    issue_counts["link_groups"] = len(groups)
    issue_counts["links_rebuilt"] = 0
    issue_counts["links_unmatched"] = 0
    group_number = 0
    for root in sorted(groups, key=str):
        buckets = {}
        for record in groups[root]:
            buckets.setdefault((record["start"], record["end"]), []).append(record)
        linkable = [bucket for bucket in buckets.values() if len(bucket) > 1]
        issue_counts["links_unmatched"] += sum(len(bucket) for bucket in buckets.values()
                                               if len(bucket) == 1)
        if not linkable:
            continue
        for bucket in linkable:
            group_number += 1
            members = sorted(bucket, key=lambda item: (item["media"] != VIDEO,
                                                       item["track"], item["clip_index"]))
            for record in members:
                replace_links(record["element"], members, group_number)
                issue_counts["links_rebuilt"] += len(members)


def apply_suffix_rename(sequence, suffix):
    name_element = sequence.find("name")
    if name_element is None:
        name_element = ET.Element("name")
        sequence.insert(0, name_element)
    original = (name_element.text or "").strip()
    if not original:
        original = "Sequence"
    new_name = original + suffix if suffix else original
    name_element.text = new_name
    return original, new_name


def collect_warnings(inspection):
    return inspection["warnings"] if inspection else []


def cut_xml(input_path, output_path=None, *, cut_ranges=None, keep_ranges=None,
            ranges_file=None, unit="sec", suffix="_cut", selector=None,
            dry_run=False, overwrite=False):
    started = time.perf_counter()
    input_path = Path(input_path)
    if not input_path.is_file():
        raise CutError(f"Input XML not found: {input_path}")
    if output_path is not None:
        output_path = Path(output_path)
        if output_path.resolve() == input_path.resolve():
            raise CutError("Refusing to overwrite the input XML; choose another --output")
        if output_path.exists() and not overwrite and not dry_run:
            raise CutError(f"Output already exists: {output_path}; pass --overwrite to replace it")
    elif not dry_run:
        raise CutError("--output is required (or use --dry-run)")

    tree = load_xml(input_path)
    root = tree.getroot()
    file_definitions = capture_file_definitions(root)
    sequence = find_sequence(root, selector)
    rate = sequence_rate(sequence)
    fps = rate["fps"]
    total = int_of(sequence, "duration", "sequence", required=False)
    if total is None or total <= 0:
        ends = [clip_range(clip)[1]
                for kind in (VIDEO, AUDIO)
                for track in media_tracks(sequence, kind)
                for clip in timed_items(track)]
        total = max(ends) if ends else 0
    if total <= 0:
        raise CutError("The sequence has no usable duration")

    inspection = inspect_sequence(input_path, selector)
    warnings = collect_warnings(inspection)
    issue_counts = {
        "clips_outside_duration": 0,
        "transitions_kept": 0,
        "transitions_dropped": 0,
        "markers_kept": 0,
        "markers_dropped": 0,
        "link_groups": 0,
        "links_rebuilt": 0,
        "links_unmatched": 0,
    }

    if sum(bool(value) for value in (cut_ranges, keep_ranges, ranges_file)) != 1:
        raise CutError("Choose exactly one of --cut-ranges, --keep-ranges or --ranges-file")
    if ranges_file:
        file_unit, file_items, file_kind = load_ranges_file(ranges_file)
        selected = normalize(file_items, file_unit, fps, total, "ranges file")
        if file_kind == "keep":
            keep = selected
            removed = complement(keep, total)
        else:
            removed = selected
    elif keep_ranges:
        check_unit(unit)
        keep = clamp_merge(parse_range_text(keep_ranges, unit, fps), total, "keep ranges")
        removed = complement(keep, total)
    else:
        check_unit(unit)
        removed = clamp_merge(parse_range_text(cut_ranges, unit, fps), total, "cut ranges")

    if not removed:
        raise CutError("Nothing would be cut: the keep ranges cover the whole sequence")
    kept_segments = complement(removed, total)
    if not kept_segments:
        raise CutError("Nothing would remain: the cut ranges cover the whole sequence")
    mapper = FrameMap(kept_segments)

    counts_before = {
        "video_clips": sum(len(timed_items(track)) for track in media_tracks(sequence, VIDEO)),
        "audio_clips": sum(len(timed_items(track)) for track in media_tracks(sequence, AUDIO)),
    }
    counts_before["clips"] = counts_before["video_clips"] + counts_before["audio_clips"]
    counts_before["links"] = sum(len(clip.findall("link"))
                                 for kind in (VIDEO, AUDIO)
                                 for track in media_tracks(sequence, kind)
                                 for clip in timed_items(track))

    used = {element.get("id") for element in root.iter() if element.get("id")}
    counter = [0]

    def next_id():
        while True:
            counter[0] += 1
            candidate = f"clipitem-{counter[0]}"
            if candidate not in used:
                used.add(candidate)
                return candidate

    id_factory = {"used": used, "next": next_id}
    records = []
    for kind in (VIDEO, AUDIO):
        for track_index, track in enumerate(media_tracks(sequence, kind), start=1):
            refresh_track(track, mapper, total, id_factory,
                          records, kind, track_index, issue_counts)

    rebuild_links(records, issue_counts)
    normalize_file_definitions(sequence, file_definitions)
    remap_markers(sequence, mapper, total, issue_counts)
    insert_text(sequence, "duration", mapper.total, ("uuid", "name"))
    name_before, name_after = apply_suffix_rename(sequence, suffix)

    counts_after = {
        "video_clips": len([record for record in records if record["media"] == VIDEO]),
        "audio_clips": len([record for record in records if record["media"] == AUDIO]),
    }
    counts_after["clips"] = counts_after["video_clips"] + counts_after["audio_clips"]
    counts_after["links"] = sum(len(record["element"].findall("link")) for record in records)

    summary = {
        "ok": True,
        "mode": "dry-run" if dry_run else "cut",
        "input": str(input_path),
        "output": None if dry_run else str(output_path),
        "sequence": {
            "id": sequence.get("id"),
            "name_before": name_before,
            "name_after": name_after,
            "rate": rate,
            "duration_before_frames": total,
            "duration_after_frames": mapper.total,
            "duration_before_seconds": round(total / fps, 6),
            "duration_after_seconds": round(mapper.total / fps, 6),
            "removed_frames": total - mapper.total,
            "removed_seconds": round((total - mapper.total) / fps, 6),
        },
        "ranges": {
            "unit": "frame",
            "removed": [{"start": start, "end": end} for start, end in removed],
            "kept": [{"start": start, "end": end} for start, end in kept_segments],
        },
        "clips_before": counts_before,
        "clips_after": counts_after,
        "transitions": {"kept": issue_counts["transitions_kept"],
                        "dropped": issue_counts["transitions_dropped"]},
        "markers": {"kept": issue_counts["markers_kept"],
                    "dropped": issue_counts["markers_dropped"]},
        "links": {"groups": issue_counts["link_groups"],
                  "rebuilt": issue_counts["links_rebuilt"],
                  "unmatched": issue_counts["links_unmatched"]},
        "clips_outside_duration": issue_counts["clips_outside_duration"],
        "warnings": warnings,
    }

    if not dry_run:
        # Copied elements keep Premiere's own whitespace; new elements are
        # written compactly. Premiere parses either form, and not re-indenting
        # keeps large exports smaller.
        body = ET.tostring(root, encoding="unicode")
        document = (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            "<!DOCTYPE xmeml>\n" + body + "\n"
        )
        write_atomic(output_path, document)
        summary["output_bytes"] = output_path.stat().st_size

    summary["elapsed_ms"] = round((time.perf_counter() - started) * 1000.0, 2)
    return summary


def write_atomic(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.{time.time_ns()}.tmp")
    try:
        with open(temporary, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()


# ---------------------------------------------------------------------------
# Command line


def build_parser():
    parser = argparse.ArgumentParser(
        description="Cut and ripple a Premiere Pro FCP7 XML sequence in whole frames"
    )
    parser.add_argument("input", type=Path, help="Sequence XML exported from Premiere")
    parser.add_argument("--inspect", action="store_true",
                        help="Report rate, duration, tracks, clips and round-trip risks")
    parser.add_argument("--output", type=Path, help="New XML path; the input is never overwritten")
    parser.add_argument("--cut-ranges", help='Ranges to remove, e.g. "1.5-3.2,10-12"')
    parser.add_argument("--keep-ranges", help='Ranges to keep, e.g. "0-2,4-6"')
    parser.add_argument("--ranges-file", type=Path,
                        help='JSON list or {"unit": "sec|frame", "ranges": [[start, end]]}')
    parser.add_argument("--unit", choices=("sec", "frame"), default="sec",
                        help="Unit for --cut-ranges and --keep-ranges (default: sec)")
    parser.add_argument("--suffix", default="_cut",
                        help="Suffix added to the sequence name (default: _cut)")
    parser.add_argument("--sequence", help="Sequence name or id when the XML holds several")
    parser.add_argument("--dry-run", action="store_true", help="Report the result without writing a file")
    parser.add_argument("--overwrite", action="store_true", help="Replace an existing --output file")
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.inspect:
            if args.cut_ranges or args.keep_ranges or args.ranges_file or args.output:
                raise CutError("--inspect cannot be combined with cut options or --output")
            result = inspect_sequence(args.input, args.sequence)
        else:
            result = cut_xml(
                args.input, args.output,
                cut_ranges=args.cut_ranges, keep_ranges=args.keep_ranges,
                ranges_file=args.ranges_file, unit=args.unit, suffix=args.suffix,
                selector=args.sequence, dry_run=args.dry_run, overwrite=args.overwrite,
            )
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (CutError, OSError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    sys.exit(main())
