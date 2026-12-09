import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
import xml.etree.ElementTree as ET
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
import premiere_xml_cut as px

TICKS_PER_SECOND = 254016000000


def rate_element(parent, timebase, ntsc):
    rate = ET.SubElement(parent, "rate")
    ET.SubElement(rate, "timebase").text = str(timebase)
    ET.SubElement(rate, "ntsc").text = "TRUE" if ntsc else "FALSE"
    return rate


def filter_element(clip, name, effect_id, params=(), keyframes=False):
    wrapper = ET.SubElement(clip, "filter")
    effect = ET.SubElement(wrapper, "effect")
    ET.SubElement(effect, "name").text = name
    ET.SubElement(effect, "effectid").text = effect_id
    ET.SubElement(effect, "effecttype").text = "filter"
    for parameter_id, value in params:
        parameter = ET.SubElement(effect, "parameter")
        ET.SubElement(parameter, "parameterid").text = parameter_id
        ET.SubElement(parameter, "name").text = parameter_id
        ET.SubElement(parameter, "value").text = str(value)
        if keyframes and parameter_id == "speed":
            keyframe = ET.SubElement(parameter, "keyframe")
            ET.SubElement(keyframe, "when").text = "0"
            ET.SubElement(keyframe, "value").text = str(value)


def build_xml(path, *, timebase=24, ntsc=False, width=1920, height=1080,
              duration=480, name="Sequence 01", video_tracks=(), audio_tracks=(),
              markers=(), transitions=()):
    """Write a synthetic but Premiere-shaped xmeml document."""
    fps = timebase * 1000.0 / 1001.0 if ntsc else float(timebase)
    root = ET.Element("xmeml", {"version": "5"})

    def write_sequence(parent, sequence_name, sequence_duration):
        sequence = ET.SubElement(parent, "sequence", {"id": "sequence-1"})
        ET.SubElement(sequence, "name").text = sequence_name
        ET.SubElement(sequence, "duration").text = str(sequence_duration)
        rate_element(sequence, timebase, ntsc)
        media = ET.SubElement(sequence, "media")
        video = ET.SubElement(media, "video")
        video_format = ET.SubElement(video, "format")
        characteristics = ET.SubElement(video_format, "samplecharacteristics")
        rate_element(characteristics, timebase, ntsc)
        ET.SubElement(characteristics, "width").text = str(width)
        ET.SubElement(characteristics, "height").text = str(height)
        audio = ET.SubElement(media, "audio")
        audio_format = ET.SubElement(audio, "format")
        audio_characteristics = ET.SubElement(audio_format, "samplecharacteristics")
        ET.SubElement(audio_characteristics, "samplerate").text = "48000"
        return sequence, video, audio

    sequence, video, audio = write_sequence(root, name, duration)
    for marker in markers:
        marker_element = ET.SubElement(sequence, "marker")
        ET.SubElement(marker_element, "name").text = marker.get("name", "Marker")
        ET.SubElement(marker_element, "in").text = str(marker["in"])
        ET.SubElement(marker_element, "out").text = str(marker.get("out", -1))

    next_clip = [0]
    next_file = [0]
    files = {}
    clip_ids = []

    def make_item(track, spec, kind, track_index):
        clip = ET.SubElement(track, spec.get("tag", "clipitem"))
        next_clip[0] += 1
        clip_id = f"clipitem-{next_clip[0]}"
        clip.set("id", clip_id)
        clip_ids.append({"id": clip_id, "group": spec.get("group"), "element": clip})
        ET.SubElement(clip, "name").text = spec.get("name", "clip.mov")
        ET.SubElement(clip, "duration").text = str(spec.get("media_duration", 10000))
        rate_element(clip, timebase, ntsc)
        ET.SubElement(clip, "start").text = str(spec["start"])
        ET.SubElement(clip, "end").text = str(spec["end"])
        source_in = spec.get("in", 0)
        source_out = spec.get("out", source_in + spec["end"] - spec["start"])
        ET.SubElement(clip, "in").text = str(source_in)
        ET.SubElement(clip, "out").text = str(source_out)
        ET.SubElement(clip, "pproTicksIn").text = str(
            int(source_in * TICKS_PER_SECOND / fps + 0.5))
        ET.SubElement(clip, "pproTicksOut").text = str(
            int(source_out * TICKS_PER_SECOND / fps + 0.5))
        key = spec.get("pathurl") or ("generator:" + spec.get("name", "generator"))
        if key in files:
            ET.SubElement(clip, "file", {"id": files[key]})
        else:
            next_file[0] += 1
            files[key] = f"file-{next_file[0]}"
            file_element = ET.SubElement(clip, "file", {"id": files[key]})
            ET.SubElement(file_element, "name").text = spec.get("name", "clip.mov")
            if spec.get("pathurl"):
                ET.SubElement(file_element, "pathurl").text = spec["pathurl"]
            if spec.get("media_source"):
                ET.SubElement(file_element, "mediaSource").text = spec["media_source"]
            rate_element(file_element, timebase, ntsc)
            ET.SubElement(file_element, "duration").text = str(spec.get("media_duration", 10000))
            file_media = ET.SubElement(file_element, "media")
            file_video = ET.SubElement(file_media, "video")
            ET.SubElement(file_video, "duration").text = str(spec.get("media_duration", 10000))
        if kind == "audio":
            source_track = ET.SubElement(clip, "sourcetrack")
            ET.SubElement(source_track, "mediatype").text = "audio"
            ET.SubElement(source_track, "trackindex").text = str(spec.get("source_track", 1))
        for effect in spec.get("filters", ()):
            filter_element(clip, effect.get("name", "Effect"), effect.get("id", "effect"),
                           effect.get("params", ()), effect.get("keyframes", False))
        if spec.get("nested"):
            nested = ET.SubElement(clip, "sequence", {"id": "sequence-nested"})
            ET.SubElement(nested, "name").text = "Nested"
            ET.SubElement(nested, "duration").text = "240"
            rate_element(nested, timebase, ntsc)
        if spec.get("multicam"):
            ET.SubElement(clip, "multicam")
        return clip

    for track_specs in video_tracks:
        track = ET.SubElement(video, "track")
        for index, spec in enumerate(track_specs, start=1):
            make_item(track, spec, "video", index)
    for track_specs in audio_tracks:
        track = ET.SubElement(audio, "track")
        for index, spec in enumerate(track_specs, start=1):
            make_item(track, spec, "audio", index)
    for transition in transitions:
        container = video if transition.get("media", "video") == "video" else audio
        tracks = container.findall("track")
        track = tracks[transition.get("track", 1) - 1]
        element = ET.SubElement(track, "transitionitem")
        ET.SubElement(element, "name").text = transition.get("name", "Cross Dissolve")
        ET.SubElement(element, "start").text = str(transition["start"])
        ET.SubElement(element, "end").text = str(transition["end"])

    # Premiere writes short link references; the cut tool rebuilds full blocks.
    groups = {}
    for entry in clip_ids:
        if entry["group"]:
            groups.setdefault(entry["group"], []).append(entry["id"])
    for entry in clip_ids:
        if not entry["group"]:
            continue
        for member in groups[entry["group"]]:
            link = ET.SubElement(entry["element"], "link")
            ET.SubElement(link, "linkclipref").text = member

    body = ET.tostring(root, encoding="unicode")
    Path(path).write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE xmeml>\n' + body + "\n",
        encoding="utf-8",
    )
    return path


def read_sequence(path):
    root = ET.parse(str(path)).getroot()
    sequence = root.find("sequence")
    if sequence is None:
        sequence = root.find("project/children/sequence")
    return root, sequence


def clips_of(sequence, kind):
    return [
        [(clip.get("id"), int(clip.findtext("start")), int(clip.findtext("end")),
          int(clip.findtext("in")), int(clip.findtext("out")))
         for clip in track.findall("clipitem")]
        for track in sequence.findall(f"media/{kind}/track")
    ]


class XmlCutTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="ahill-xml-cut-")
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)

    def source(self, **kwargs):
        path = self.base / "sequence.xml"
        build_xml(path, **kwargs)
        return path

    def assert_links_consistent(self, root):
        ids = [clip.get("id") for clip in root.iter("clipitem")]
        self.assertEqual(len(ids), len(set(ids)), "clipitem ids must be unique")
        for link in root.iter("link"):
            reference = link.findtext("linkclipref")
            self.assertIn(reference, ids, "link points at a missing clip")

    def test_inspect_reports_sequence_metadata(self):
        path = self.source(
            video_tracks=[[{"start": 0, "end": 240, "pathurl": "file://localhost/a.mov", "group": "g1"}],
                          [{"start": 0, "end": 480, "pathurl": "file://localhost/b.mov"}]],
            audio_tracks=[[{"start": 0, "end": 240, "pathurl": "file://localhost/a.mov", "group": "g1"}]],
            markers=[{"in": 120, "name": "review"}],
        )
        report = px.inspect_sequence(path)
        self.assertEqual(report["sequence"]["rate"], {"timebase": 24, "ntsc": False, "fps": 24.0})
        self.assertEqual(report["sequence"]["duration_frames"], 480)
        self.assertEqual(report["sequence"]["duration_seconds"], 20.0)
        self.assertEqual((report["sequence"]["width"], report["sequence"]["height"]), (1920, 1080))
        self.assertEqual(report["video"], {"tracks": 2, "clips": 2})
        self.assertEqual(report["audio"]["tracks"], 1)
        self.assertEqual(report["audio"]["clips"], 1)
        self.assertEqual(report["markers"], 1)
        self.assertFalse(report["roundtrip_risk"])
        self.assertEqual(report["warnings"], [])

    def test_cut_splits_all_tracks_ripples_and_preserves_input(self):
        path = self.source(
            video_tracks=[[
                {"start": 0, "end": 240, "pathurl": "file://localhost/a.mov", "group": "g1",
                 "name": "A.mov", "in": 100, "out": 340},
                {"start": 240, "end": 480, "pathurl": "file://localhost/b.mov", "name": "B.mov"},
            ]],
            audio_tracks=[[
                {"start": 0, "end": 240, "pathurl": "file://localhost/a.mov", "group": "g1"},
                {"start": 240, "end": 480, "pathurl": "file://localhost/b.mov"},
            ]],
        )
        before = path.read_bytes()
        output = self.base / "sequence_cut.xml"
        summary = px.cut_xml(path, output, cut_ranges="3-5")

        self.assertEqual(path.read_bytes(), before, "the exported original must not change")
        self.assertEqual(summary["sequence"]["name_after"], "Sequence 01_cut")
        self.assertEqual(summary["sequence"]["duration_after_frames"], 432)
        self.assertEqual(summary["sequence"]["removed_frames"], 48)
        self.assertEqual(summary["clips_before"]["clips"], 4)
        self.assertEqual(summary["clips_after"]["clips"], 6)

        root, sequence = read_sequence(output)
        self.assertEqual(sequence.findtext("name"), "Sequence 01_cut")
        self.assertEqual(sequence.findtext("duration"), "432")
        self.assertEqual(sequence.findtext("rate/timebase"), "24")
        self.assertEqual(sequence.findtext("rate/ntsc"), "FALSE")
        video = clips_of(sequence, "video")[0]
        self.assertEqual([(start, end) for _, start, end, _, _ in video],
                         [(0, 72), (72, 192), (192, 432)])
        self.assertEqual([(source_in, source_out) for _, _, _, source_in, source_out in video],
                         [(100, 172), (220, 340), (0, 240)])
        audio = clips_of(sequence, "audio")[0]
        self.assertEqual([(start, end) for _, start, end, _, _ in audio],
                         [(0, 72), (72, 192), (192, 432)])
        definitions = [item for item in root.iter("file")
                       if item.get("id") == "file-1" and len(item) > 0]
        self.assertEqual(len(definitions), 1, "one full <file> definition per id")
        self.assertTrue(definitions[0].findtext("pathurl").endswith("a.mov"))
        self.assert_links_consistent(root)

        by_id = {clip.get("id"): clip for clip in root.iter("clipitem")}
        for clip in root.iter("clipitem"):
            refs = [link.findtext("linkclipref") for link in clip.findall("link")]
            if not refs:
                continue
            starts = {(by_id[ref].findtext("start"), by_id[ref].findtext("end")) for ref in refs}
            self.assertEqual(len(starts), 1, "linked pieces must share one time range")

    def test_multiple_video_and_audio_tracks_share_the_cut(self):
        path = self.source(
            duration=480,
            video_tracks=[
                [{"start": 0, "end": 240, "pathurl": "file://localhost/a.mov", "group": "g1"},
                 {"start": 240, "end": 480, "pathurl": "file://localhost/b.mov"}],
                [{"start": 0, "end": 480, "pathurl": "file://localhost/overlay.mov",
                  "group": "g2", "in": 50, "out": 530}],
            ],
            audio_tracks=[
                [{"start": 0, "end": 240, "pathurl": "file://localhost/a.mov", "group": "g1"},
                 {"start": 240, "end": 480, "pathurl": "file://localhost/b.mov"}],
                [{"start": 0, "end": 480, "pathurl": "file://localhost/music.wav",
                  "group": "g2", "name": "music.wav"}],
            ],
        )
        output = self.base / "multi_cut.xml"
        summary = px.cut_xml(path, output, cut_ranges="3-5")
        self.assertEqual(summary["clips_after"]["video_clips"], 5)
        self.assertEqual(summary["clips_after"]["audio_clips"], 5)
        root, sequence = read_sequence(output)
        for kind in ("video", "audio"):
            for track in clips_of(sequence, kind):
                self.assertEqual(track[0][1], 0)
                self.assertEqual(track[-1][2], 432)
                for previous, current in zip(track, track[1:]):
                    self.assertEqual(previous[2], current[1], "ripple leaves no overlap or gap")
        overlay = clips_of(sequence, "video")[1]
        self.assertEqual([(start, end) for _, start, end, _, _ in overlay], [(0, 72), (72, 432)])
        self.assertEqual([(source_in, source_out) for _, _, _, source_in, source_out in overlay],
                         [(50, 122), (170, 530)])
        self.assert_links_consistent(root)

    def test_ntsc_2997_cut_uses_whole_frames(self):
        path = self.source(
            timebase=30, ntsc=True, duration=300,
            video_tracks=[[{"start": 0, "end": 300, "pathurl": "file://localhost/ntsc.mov",
                            "group": "g1"}]],
            audio_tracks=[[{"start": 0, "end": 300, "pathurl": "file://localhost/ntsc.mov",
                            "group": "g1"}]],
        )
        output = self.base / "ntsc_cut.xml"
        summary = px.cut_xml(path, output, cut_ranges="1-2")
        self.assertEqual(summary["ranges"]["removed"], [{"start": 30, "end": 60}])
        self.assertEqual(summary["sequence"]["duration_after_frames"], 270)
        self.assertEqual(summary["sequence"]["rate"], {
            "timebase": 30, "ntsc": True, "fps": 30 * 1000.0 / 1001.0})
        _root, sequence = read_sequence(output)
        self.assertEqual(sequence.findtext("rate/ntsc"), "TRUE")
        video = clips_of(sequence, "video")[0]
        self.assertEqual([(start, end) for _, start, end, _, _ in video], [(0, 30), (30, 270)])

    def test_5994_keep_ranges_file_keeps_exact_frames(self):
        path = self.source(
            timebase=60, ntsc=True, duration=600,
            video_tracks=[[{"start": 0, "end": 600, "pathurl": "file://localhost/hfr.mov"}]],
        )
        ranges = self.base / "ranges.json"
        ranges.write_text(json.dumps({"unit": "frame", "keep": [[0, 120], [300, 420]]}),
                          encoding="utf-8")
        output = self.base / "hfr_cut.xml"
        summary = px.cut_xml(path, output, ranges_file=ranges)
        self.assertEqual(summary["sequence"]["duration_after_frames"], 240)
        self.assertEqual(summary["ranges"]["removed"],
                         [{"start": 120, "end": 300}, {"start": 420, "end": 600}])
        video = clips_of(sequence := read_sequence(output)[1], "video")[0]
        self.assertEqual([(start, end) for _, start, end, _, _ in video],
                         [(0, 120), (120, 240)])
        self.assertEqual(sequence.findtext("rate/timebase"), "60")
        self.assertEqual(sequence.findtext("rate/ntsc"), "TRUE")

    def test_ranges_file_cut_and_timecode_text(self):
        path = self.source(
            video_tracks=[[{"start": 0, "end": 480, "pathurl": "file://localhost/a.mov"}]],
        )
        ranges = self.base / "cut.json"
        ranges.write_text(json.dumps({"unit": "sec", "cut": [[1, 2]]}), encoding="utf-8")
        first = self.base / "from_file.xml"
        summary = px.cut_xml(path, first, ranges_file=ranges)
        self.assertEqual(summary["sequence"]["duration_after_frames"], 456)

        second = self.base / "from_timecode.xml"
        summary = px.cut_xml(path, second, cut_ranges="00:00:02-00:00:03")
        self.assertEqual(summary["ranges"]["removed"], [{"start": 48, "end": 72}])

    def test_korean_windows_pathurl_is_preserved_verbatim(self):
        pathurl = ("file://localhost/C%3a/Users/editor/Videos/"
                   "%ED%95%9C%EA%B8%80%20%ED%81%B4%EB%A6%BD.mov")
        path = self.source(
            video_tracks=[[{"start": 0, "end": 240, "pathurl": pathurl, "name": "한글 클립.mov"}]],
        )
        output = self.base / "hangul_cut.xml"
        px.cut_xml(path, output, cut_ranges="2-3")
        text = output.read_text(encoding="utf-8")
        self.assertIn(pathurl, text)
        _root, sequence = read_sequence(output)
        self.assertEqual(sequence.findtext("media/video/track/clipitem/file/pathurl"), pathurl)
        self.assertEqual(sequence.findtext("media/video/track/clipitem/file/name"), "한글 클립.mov")

    def test_removed_first_clip_promotes_the_surviving_file_reference(self):
        path = self.source(
            video_tracks=[[
                {"start": 0, "end": 120, "pathurl": "file://localhost/same.mov"},
                {"start": 120, "end": 240, "pathurl": "file://localhost/same.mov"},
            ]],
        )
        # The fixture gives the first clip the only full <file> definition.
        output = self.base / "promoted.xml"
        px.cut_xml(path, output, cut_ranges="0-5")
        root, sequence = read_sequence(output)
        files = [item for item in sequence.iter("file") if item.get("id") == "file-1"]
        self.assertEqual(len(files), 1)
        self.assertEqual(files[0].findtext("pathurl"), "file://localhost/same.mov")
        self.assertEqual(len(clips_of(sequence, "video")[0]), 1)

    def test_inspect_detects_loss_risks(self):
        path = self.source(
            duration=480,
            video_tracks=[[
                {"start": 0, "end": 120, "pathurl": "file://localhost/title.mogrt", "name": "title.mogrt"},
                {"start": 120, "end": 240, "pathurl": "file://localhost/speed.mov",
                 "filters": [{"name": "Time Remap", "id": "timeremap",
                              "params": [("speed", 160), ("reverse", "FALSE")],
                              "keyframes": True}]},
                {"start": 240, "end": 360, "pathurl": "file://localhost/fx.mov",
                 "filters": [{"name": "Lumetri Color", "id": "lumetri"}]},
                {"start": 360, "end": 420, "pathurl": "file://localhost/nested.mov", "nested": True},
                {"start": 420, "end": 480, "pathurl": "file://localhost/multi.mov", "multicam": True},
            ]],
            transitions=[{"start": 60, "end": 84}],
        )
        report = px.inspect_sequence(path)
        codes = {warning["code"] for warning in report["warnings"]}
        self.assertTrue({"motion_graphics", "time_remap", "effect",
                         "nested_sequence", "multicam", "transition"} <= codes)
        self.assertTrue(report["roundtrip_risk"])
        self.assertEqual(report["risks"]["motion_graphics"][0]["name"], "title.mogrt")
        self.assertTrue(report["risks"]["time_remap"][0]["variable"])
        self.assertEqual(report["risks"]["effects"][0]["name"], "Lumetri Color")

    def test_variable_time_remap_refuses_only_when_a_boundary_crosses_it(self):
        remap = {"name": "Time Remap", "id": "timeremap",
                 "params": [("speed", 100), ("reverse", "FALSE")], "keyframes": True}
        path = self.source(
            video_tracks=[[
                {"start": 0, "end": 240, "pathurl": "file://localhost/speed.mov", "filters": [remap]},
                {"start": 240, "end": 480, "pathurl": "file://localhost/plain.mov"},
            ]],
        )
        with self.assertRaisesRegex(px.CutError, "Time Remap"):
            px.cut_xml(path, self.base / "bad.xml", cut_ranges="2-3")
        self.assertFalse((self.base / "bad.xml").exists())

        # A cut outside the retimed clip splits nothing and is allowed.
        output = self.base / "good.xml"
        summary = px.cut_xml(path, output, cut_ranges="12-13")
        self.assertEqual(summary["sequence"]["duration_after_frames"], 456)
        # Removing the retimed clip entirely is also allowed.
        output2 = self.base / "removed.xml"
        summary2 = px.cut_xml(path, output2, cut_ranges="0-10")
        self.assertEqual(summary2["clips_after"]["video_clips"], 1)

    def test_constant_speed_clip_maps_source_frames(self):
        path = self.source(
            duration=100,
            video_tracks=[[{
                "start": 0, "end": 100, "pathurl": "file://localhost/speed.mov",
                "in": 0, "out": 200,
                "filters": [{"name": "Time Remap", "id": "timeremap",
                             "params": [("speed", 200), ("reverse", "FALSE")]}],
            }]],
        )
        output = self.base / "speed_cut.xml"
        px.cut_xml(path, output, keep_ranges="50-100", unit="frame")
        _root, sequence = read_sequence(output)
        video = clips_of(sequence, "video")[0]
        self.assertEqual(video[0][1:], (0, 50, 100, 200))

    def test_markers_and_transitions_follow_the_ripple(self):
        path = self.source(
            video_tracks=[[{"start": 0, "end": 240, "pathurl": "file://localhost/a.mov"},
                           {"start": 240, "end": 480, "pathurl": "file://localhost/b.mov"}]],
            markers=[{"in": 120, "name": "keep"}, {"in": 60, "name": "drop"}],
            transitions=[{"start": 200, "end": 212, "track": 1},
                         {"start": 90, "end": 102, "track": 1}],
        )
        output = self.base / "marks_cut.xml"
        summary = px.cut_xml(path, output, cut_ranges="2-4")
        self.assertEqual(summary["markers"], {"kept": 1, "dropped": 1})
        self.assertEqual(summary["transitions"], {"kept": 1, "dropped": 1})
        _root, sequence = read_sequence(output)
        markers = sequence.findall("marker")
        self.assertEqual([(marker.findtext("name"), marker.findtext("in")) for marker in markers],
                         [("keep", "72")])
        transitions = sequence.findall("media/video/track/transitionitem")
        self.assertEqual([(item.findtext("start"), item.findtext("end")) for item in transitions],
                         [("152", "164")])

    def test_generator_items_move_with_the_timeline(self):
        path = self.source(
            video_tracks=[[
                {"start": 0, "end": 120, "pathurl": "file://localhost/a.mov"},
                {"tag": "generatoritem", "start": 120, "end": 240, "name": "Title",
                 "media_source": "BlackVideo"},
            ]],
        )
        output = self.base / "generator_cut.xml"
        px.cut_xml(path, output, cut_ranges="0-1")
        _root, sequence = read_sequence(output)
        items = [(item.tag, item.findtext("start"), item.findtext("end"))
                 for item in sequence.find("media/video/track")]
        self.assertEqual(items, [("clipitem", "0", "96"), ("generatoritem", "96", "216")])

    def test_dry_run_output_guards_and_overwrite(self):
        path = self.source(
            video_tracks=[[{"start": 0, "end": 480, "pathurl": "file://localhost/a.mov"}]],
        )
        output = self.base / "guarded.xml"
        dry = px.cut_xml(path, output, cut_ranges="1-2", dry_run=True)
        self.assertEqual(dry["mode"], "dry-run")
        self.assertIsNone(dry["output"])
        self.assertFalse(output.exists())

        px.cut_xml(path, output, cut_ranges="1-2")
        original = output.read_bytes()
        with self.assertRaisesRegex(px.CutError, "already exists"):
            px.cut_xml(path, output, cut_ranges="2-3")
        self.assertEqual(output.read_bytes(), original)
        px.cut_xml(path, output, cut_ranges="2-3", overwrite=True)
        self.assertNotEqual(output.read_bytes(), original)

        with self.assertRaisesRegex(px.CutError, "overwrite the input"):
            px.cut_xml(path, path, cut_ranges="1-2")

    def test_cli_inspect_and_cut_report_json(self):
        path = self.source(
            video_tracks=[[{"start": 0, "end": 240, "pathurl": "file://localhost/a.mov"}]],
        )
        inspected = subprocess.run(
            [sys.executable, str(ROOT / "scripts/premiere_xml_cut.py"), "--inspect", str(path)],
            capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(inspected.returncode, 0, inspected.stderr)
        self.assertEqual(json.loads(inspected.stdout)["mode"], "inspect")

        output = self.base / "cli_cut.xml"
        cut = subprocess.run(
            [sys.executable, str(ROOT / "scripts/premiere_xml_cut.py"), str(path),
             "--output", str(output), "--cut-ranges", "1-2"],
            capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(cut.returncode, 0, cut.stderr)
        self.assertEqual(json.loads(cut.stdout)["mode"], "cut")
        self.assertTrue(output.exists())

        failed = subprocess.run(
            [sys.executable, str(ROOT / "scripts/premiere_xml_cut.py"), str(path),
             "--output", str(self.base / "never.xml")],
            capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(failed.returncode, 1)
        self.assertIn("error", json.loads(failed.stderr))

    def test_300_cuts_stay_within_a_few_seconds(self):
        cuts = []
        video = []
        audio = []
        frame = 0
        for index in range(600):
            video.append({"start": frame, "end": frame + 12,
                          "pathurl": f"file://localhost/shot_{index:04d}.mov", "group": f"g{index}"})
            audio.append({"start": frame, "end": frame + 12,
                          "pathurl": f"file://localhost/shot_{index:04d}.mov", "group": f"g{index}"})
            if index < 300:
                cuts.append((frame + 3, frame + 6))
            frame += 12
        text = ",".join(f"{start}-{end}" for start, end in cuts)
        path = self.base / "large.xml"
        build_xml(path, duration=frame, video_tracks=[video], audio_tracks=[audio])

        output = self.base / "large_cut.xml"
        started = time.perf_counter()
        summary = px.cut_xml(path, output, cut_ranges=text, unit="frame")
        elapsed = time.perf_counter() - started
        self.assertEqual(summary["sequence"]["duration_before_frames"], 7200)
        self.assertEqual(summary["sequence"]["duration_after_frames"], 7200 - 300 * 3)
        self.assertEqual(summary["clips_after"]["video_clips"], 900)
        self.assertLess(elapsed, 5.0, f"300 cuts took {elapsed:.2f}s")
        _root, sequence = read_sequence(output)
        self.assert_links_consistent(_root)
        self.assertEqual(sequence.findtext("duration"), str(7200 - 900))

    def test_new_files_are_in_release_manifest_and_skill_bundle(self):
        manifest = json.loads((ROOT / "release-files.json").read_text(encoding="utf-8"))["files"]
        for relative in ("scripts/premiere_xml_cut.py", "tests/test_xml_cut.py"):
            self.assertIn(relative, manifest)
            self.assertTrue((ROOT / relative).is_file())
        import toolkit
        self.assertIn("scripts/premiere_xml_cut.py",
                      toolkit.SKILL_BUNDLES["ahill-adobe-editing"])
        result = subprocess.run([sys.executable, str(ROOT / "toolkit.py"), "check-release"],
                                capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(json.loads(result.stdout)["passed"])

    def test_package_skills_includes_the_xml_script(self):
        import toolkit
        result = toolkit.package_skills(self.base / "skills", root=ROOT)
        archive_path = next(Path(item["archive"]) for item in result["skills"]
                            if item["skill"] == "ahill-adobe-editing")
        with zipfile.ZipFile(archive_path) as archive:
            self.assertIn("scripts/premiere_xml_cut.py", archive.namelist())


if __name__ == "__main__":
    unittest.main()
