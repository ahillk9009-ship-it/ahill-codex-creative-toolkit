# Validation scope

[한국어](../VALIDATION.md) | [English](VALIDATION.md) | [README](../../README.en.md)

This guide distinguishes reproducible package checks from checks that require actual Adobe applications.

## Version 0.1.4 checks (2026-12-09)

On Linux, 64 Python and 22 Node tests passed, together with `check-release` (77 files, 0 issues) and `package-skills` (4 ZIPs, 22 files). New coverage on top of 0.1.3:

- 24 fps, 29.97 fps NTSC (`ntsc=TRUE`) and 59.94 fps sequences retain `timebase`/`ntsc`, and second ranges convert to the nearest whole frame.
- Linked clips on multiple video and audio tracks split at the same points, keep exact timeline positions and source in/out, and every `<link>` names an existing clip id; linked pieces share one time range.
- The input XML bytes never change, the sequence name gets `_cut`, and an existing output is preserved unless `--overwrite` is given.
- A Windows path with percent-encoded Korean file name in `pathurl` is identical in the output.
- `--inspect` detects `.mogrt`, Time Remap (variable and constant), other effects, nested sequences, multicam, transitions and mixed frame rates. A cut crossing a variable-speed Time Remap clip is refused; a constant 200% clip splits source in/out by the same ratio.
- Markers, transitions and generator items follow the ripple, and dropped markers/transitions are counted.
- 300 cut ranges over 1,200 clips (600 video + 600 audio) produced 1,800 pieces in 0.17-0.19 s (three runs, Linux).

Not verified: re-import, playback and audio checks in a real Premiere Pro, a Windows rerun, and whether effects, `.mogrt` or multicam structures that FCP7 XML cannot carry survive in the host.

## Version 0.1.3 checks (2026-12-07)

On Linux, 46 Python and 22 Node tests passed, together with `check-release`, `package-skills` and `bash -n setup.sh`. New coverage on top of 0.1.2:

- Each of the four skills becomes a standalone ZIP with `SKILL.md` at the archive root, no remaining `{{TOOLKIT_ROOT}}`, and every `.`-relative link in `SKILL.md` resolving inside the ZIP.
- Rebuilding from identical input yields the same SHA-256, and packaging refuses credentials, personal home paths, absolute installation paths and missing bundled assets before writing anything.
- `scripts/fill_handoff.py` fills only resolution, rational frame rate, duration, colour space and audio sample rate from ffprobe JSON, leaves the rest `null`, handles `0/0` frame rates and missing streams, and measures a generated one-second clip with a real ffprobe.
- `setup.sh` passes a syntax check, rejects an unknown profile, and writes nothing in `--dry-run` (the plan is the only stdout).
- Manual smoke test: an unzipped `ahill-creative-handoff` runs `toolkit.py new-project` and `fill_handoff.py`, and an unzipped `ahill-work-memory` runs `memory.py save/search`, all without a full installation.

Not verified: a Windows rerun, actual Adobe editing/saving/rendering, and a marketplace listing screen such as Agensi.

## Version 0.1.2 checks (2026-09-10)

On Windows, 28 Python and 22 Node tests passed. In addition to the supplied 0.1.1 installer recovery, observation separation and token validation fixes, regression coverage checks:

- Queued edits are rejected after an unconfirmed timeout, and new edits resume only after the exact late terminal result.
- Reconnecting, unrelated results and cancellation acceptance cannot release an uncertain edit fence.
- The originating connection's cancellation bypasses the edit queue; another connection's cancellation is rejected.
- An installed CLI follows its custom directory despite a different CODEX_HOME, while explicit target overrides remain effective.

The core regression cases failed against the old implementation and passed after the fixes. Node tests use simulated panels, temporary ports and shortened timeouts. They do not establish actual Adobe editing/saving/rendering or project integrity during service failures. Restarting a process does not prove host completion; follow the [recovery procedure](ADOBE.md#timeouts-and-cancellation-v012).

## Recorded package checks

The following were verified in temporary Windows work directories on 2026-09-09:

| Check | Result |
|---|---|
| Python behavior tests | 23 passed |
| Node shared-bridge/panel tests | 16 passed |
| MCP initialization and tool listing | Passed with the portable launcher connected to a simulated UXP hub |
| Korean semantic memory | Recall, project isolation, corrections and reindexing passed with network socket connections blocked |
| Premiere patch | Applied three files to a fresh npm 1.14.5 panel copy; repeated application was idempotent |
| Photoshop patch | Applied four files to an original 2.0.1 distribution copy; repeated application was idempotent |
| Windows PowerShell installer | Installed four skills into a temporary path containing spaces |
| Skill format | All four passed the OpenAI skill-creator validator |
| Distribution | Local documentation links, release allowlist and basic secret-pattern checks passed |

The semantic test reused prepared dependencies and model files. Downloading every optional dependency/model on a clean computer was not revalidated. These tests did not open Adobe or modify the original production panels or Codex configuration.

## Reproduce automated checks

```powershell
python -m unittest discover -s tests -v
npm ci --prefix adobe/premiere --ignore-scripts --no-audit --no-fund
npm test --prefix adobe/premiere
python toolkit.py check-release
```

Python tests cover installation and reinstallation, Unicode/space-containing paths, preservation of user edits, TOML comments/settings, backups, guarded patches, project scaffolding, memory history and isolation, concurrent saves, and release contents.

Node tests use simulated panels and temporary local ports. They exercise multiple clients, authentication rejection, command serialization, reconnects, interrupted-mutation behavior, UXP cryptography compatibility, folder cancellation and connection-setting restoration. They do not verify every Adobe API.

Run the optional semantic check using your prepared virtual environment:

```powershell
<semantic-python> tests/semantic_smoke.py
```

Replace `<semantic-python>` with the actual environment's Python executable. The test uses a temporary database, not your existing memories, and requires a prepared model cache.

## Manual checks on another computer

- Confirm that a fresh Codex session discovers the skills and registered tools.
- Verify the path and version of each panel actually loaded by Premiere, Photoshop or After Effects.
- Query real host, project, sequence and layer state after pairing.
- Use a synthetic project to test editing, saving, previews and exports.
- Restart applications to check pairing persistence and reconnection.
- Inspect rendered output and listen to audio when required.

Historical success on the source workstation does not establish compatibility on another user's computer. CI targets Windows and Ubuntu; check the [current workflow result](https://github.com/ahillk9009-ship-it/ahill-codex-creative-toolkit/actions/workflows/test.yml) for the commit you are using.
