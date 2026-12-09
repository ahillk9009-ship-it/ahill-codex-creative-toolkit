# Changelog / 변경 이력

## 0.1.4 — 2026-12-09

### 한국어

- `scripts/premiere_xml_cut.py`를 추가했습니다. Premiere Pro가 내보낸 FCP7 XML(xmeml v4/v5) 시퀀스를 표준 라이브러리만으로 읽어, 지정 구간을 정수 프레임 단위로 자르고 남은 클립을 앞으로 당겨(리플) 새 XML로 씁니다. 대량 컷·무음 제거·빈칸 닫기를 MCP 편집 루프 없이 한 번에 처리하는 1차 가편용입니다.
- `--inspect`는 해상도, `rate`(`timebase`, `ntsc`), 총 길이, 비디오·오디오 트랙/클립 수와 함께 모션 그래픽(`.mogrt`), Time Remap, 복합 이펙트, 중첩 시퀀스, 멀티캠, 조정 레이어, 프레임레이트 불일치, 오프라인 참조, 트랜지션을 JSON 경고로 보고합니다.
- `--cut-ranges`, `--keep-ranges`, `--ranges-file`(초 또는 프레임, JSON)로 구간을 받고, `--dry-run`은 파일을 쓰지 않은 채 결과 요약(원본→결과 클립 수, 단축 길이, 경고)을 출력합니다. 입력 XML은 덮어쓰지 않으며, 출력이 이미 있으면 `--overwrite` 없이는 중단합니다. 시퀀스 이름에는 `--suffix`(기본 `_cut`)가 붙습니다.
- `timebase`/`ntsc`, `<file id>`, `<pathurl>`(Windows 경로·한글 파일명의 퍼센트 인코딩 포함)을 그대로 보존합니다. 비디오·오디오 트랙이 하나의 정수 프레임 타임라인 매핑을 쓰므로 컷 지점의 A/V 싱크가 밀리지 않고, `pproTicksIn/Out`도 같은 비율로 갱신합니다. 링크드 클립 `<link>`는 새 조각 ID로 다시 묶고, 짝을 찾지 못한 조각은 링크 없이 정확한 위치에 둡니다. 마커·트랜지션은 유지되는 구간만 이동하고 빠진 것은 개수로 보고합니다.
- 가변 속도·프리즈·역재생 Time Remap 클립을 가로지르는 컷은 클립 이름과 함께 거부합니다. 일정 배속(예: 200%)은 소스 in/out을 비율에 맞춰 분할합니다.
- `skills/ahill-adobe-editing`에 하이브리드 레시피를 추가했습니다. 1차 가편은 XML 왕복으로, 효과·`.mogrt` 자막·색보정·최종 출력은 기존 `ahill_premiere` UXP MCP로 이어갑니다. `docs/ADOBE.md`와 `docs/en/ADOBE.md`에 사용법과 주의사항을, `release-files.json`·`SKILL_BUNDLES`·`package-skills`에 새 스크립트와 테스트를 반영했습니다.
- 자동 검사: Python 64개, Node 22개 통과, `check-release`(77개 파일, 이슈 0건), `package-skills`(4개 ZIP, 22개 파일). 24/29.97 NTSC/59.94, 다중 비디오·오디오 트랙, 한글 `pathurl`, 마커·트랜지션·생성 아이템, 위험 요소 감지, 300컷 성능(1,200클립 → 1,800조각, 0.17~0.19초, Linux)을 포함합니다.
- 남은 한계: 실제 Premiere Pro에서의 재임포트·재생·오디오 확인은 이 환경에서 하지 못했습니다. FCP7 XML이 담지 못하는 효과·`.mogrt`·일부 멀티캠 구조는 왕복 후 유지되지 않으며, VFR 휴대폰 원본은 XML 내보내기 전에 CFR로 변환하는 편이 안전합니다.

### English

- Adds `scripts/premiere_xml_cut.py`, which reads a Premiere Pro FCP7 XML (xmeml v4/v5) sequence using only the standard library, removes or keeps ranges in whole frames, ripples the remaining clips and writes a new XML. It is a first-pass tool for large cuts, silence removal and gap closing without an MCP edit loop.
- `--inspect` reports resolution, `rate` (`timebase`, `ntsc`), duration, video/audio track and clip counts, plus JSON warnings for Motion Graphics (`.mogrt`), Time Remap, other effects, nested sequences, multicam, adjustment layers, mixed frame rates, offline references and transitions.
- `--cut-ranges`, `--keep-ranges` and `--ranges-file` accept seconds or frames (JSON), and `--dry-run` reports the result (clips before/after, removed length, warnings) without writing. The input XML is never overwritten; an existing output requires `--overwrite`, and the sequence name gets `--suffix` (default `_cut`).
- Preserves `timebase`/`ntsc`, `<file id>` and `<pathurl>` (including Windows paths and percent-encoded Korean file names). Video and audio tracks share one integer-frame timeline map, so A/V sync cannot drift at a cut; `pproTicksIn/Out` are updated at the same ratio. Linked clips get rebuilt `<link>` blocks with new piece ids, and pieces without a partner stay unlinked in the correct position. Markers and transitions are remapped when kept and counted when dropped.
- A cut crossing a variable-speed, freeze or reversed Time Remap clip is refused with the clip name; constant speed (for example 200%) splits source in/out by the same ratio.
- Adds a hybrid recipe to `skills/ahill-adobe-editing`: first-pass cutting through the XML round trip, then effects, `.mogrt` captions, colour and the final render through the existing `ahill_premiere` UXP MCP. Documents usage and cautions in `docs/ADOBE.md` and `docs/en/ADOBE.md`, and registers the new script and test in `release-files.json`, `SKILL_BUNDLES` and `package-skills`.
- Automated coverage: 64 Python and 22 Node tests, `check-release` (77 files, 0 issues) and `package-skills` (4 ZIPs, 22 files). Covers 24/29.97 NTSC/59.94, multiple video and audio tracks, Korean `pathurl`, markers, transitions, generator items, risk detection and a 300-cut run (1,200 clips to 1,800 pieces in 0.17-0.19 s on Linux).
- Limits: re-import, playback and audio checks in a real Premiere Pro were not possible in this environment. Effects, `.mogrt` and some multicam structures that FCP7 XML cannot carry do not survive the round trip, and VFR phone footage is safer conformed to CFR before export.

## 0.1.3 — 2026-12-07

### 한국어

- 스킬 4개를 각각 단독 ZIP으로 묶는 `toolkit.py package-skills`(`--output-dir`, 기본 `dist/skills`)를 추가했습니다. 각 ZIP에는 `SKILL.md`와 그 스킬이 참조하는 문서·스크립트·템플릿만 들어가고, `{{TOOLKIT_ROOT}}`는 `.`로 바뀌어 `toolkit.py` 전체 설치 없이 동작합니다.
- ZIP을 쓰기 전에 `check-release`와 같은 유출 검사(자격 증명·개인 홈 경로·개인 키), 절대 설치 경로, 빠진 첨부 파일, frontmatter 이름을 확인합니다. 같은 입력은 바이트 단위로 같은 ZIP을 만듭니다.
- 스킬 4개에 `## Workflow recipes` 절을 추가했습니다. Premiere 시퀀스 복제→무음·마커·자막→검토 출력→검사 인계, After Effects 실행 전 가이드와 상태 확인, Photoshop 레이어 검증, 연결 끊김 대응, PSD→AE→Premiere 자산 체크리스트, 공개 자료 수집→스크린샷 검증→출처·날짜 인용, 기억 검색·저장·정정 예시를 담았습니다.
- `scripts/fill_handoff.py`를 추가했습니다. ffprobe JSON에서 해상도, 유리 프레임레이트, 길이, 색 공간, 오디오 샘플레이트를 `templates/handoff.json` 구조로 채우고, 측정하지 못한 값은 `null`로 남깁니다. `verification` 항목은 사람이 확인하기 전까지 false이며, `--media`로 ffprobe를 직접 실행하거나 `--probe`로 저장한 JSON을 쓸 수 있습니다.
- 가상 데이터만 쓰는 예시 `templates/examples/shorts-vlog-brief.md`, `shorts-vlog-handoff.json`을 추가했습니다.
- macOS·Linux용 `setup.sh`를 추가했습니다. `setup.ps1`과 같은 프로필(`core`, `research`, `adobe`, `design`, `full`), `--target`, `--skills-home`, `--dry-run`을 지원하고 stdout에는 `toolkit.py`의 JSON만 출력합니다.
- `release-files.json`에 새 파일을 등록했고, GitHub Actions에서 `package-skills`와 `bash -n setup.sh`를 확인합니다.
- 자동 검사: Python 46개, Node 22개 통과. 실제 Adobe 앱 내부의 편집·저장·출력과 스킬 마켓플레이스 등록은 별도 검증이 필요합니다.

### English

- Adds `toolkit.py package-skills` (`--output-dir`, default `dist/skills`), which builds one standalone ZIP per skill. Each ZIP holds `SKILL.md` plus only the documents, scripts and templates that skill references, with `{{TOOLKIT_ROOT}}` rewritten to `.` so no global toolkit install is needed.
- Validates every ZIP before writing it: the same leak checks as `check-release` (credentials, personal home paths, private keys), absolute installation paths, missing bundled assets and frontmatter names. Identical input produces byte-identical archives.
- Adds a `## Workflow recipes` section to all four skills: Premiere duplicate-sequence → silence/marker/caption → review export → inspection handoff, After Effects guide/status checks before execution, Photoshop layer verification, connection-loss handling, a PSD → AE → Premiere asset checklist, public-source collection → screenshot verification → source/date citation, and memory search, save and correction examples.
- Adds `scripts/fill_handoff.py`, which fills the `templates/handoff.json` structure from ffprobe JSON with resolution, rational frame rate, duration, colour space and audio sample rate, leaving anything unmeasured as `null`. `verification` stays false until a person checks it; use `--media` to run ffprobe or `--probe` for saved JSON.
- Adds synthetic examples `templates/examples/shorts-vlog-brief.md` and `shorts-vlog-handoff.json` with no real client or personal data.
- Adds `setup.sh` for macOS and Linux with the same profiles as `setup.ps1` (`core`, `research`, `adobe`, `design`, `full`) plus `--target`, `--skills-home` and `--dry-run`; stdout carries only the toolkit JSON.
- Registers the new files in `release-files.json`, and CI now runs `package-skills` and `bash -n setup.sh`.
- Automated coverage: 46 Python and 22 Node tests. Actual Adobe editing, saving and rendering, and skill marketplace listings still require separate verification.

## 0.1.2 — 2026-09-10

### 한국어

- 제공된 0.1.1 수정 자료의 설치 중단 재시도, Premiere 조회·대기 분리, 기존 토큰 형식 검사를 반영했습니다.
- 응답을 받지 못한 편집이 있으면 후속 편집을 차단하고, 동일 패널·요청의 확정 결과가 도착했을 때 해제합니다. 단순 재접속이나 취소 접수는 해제 조건이 아닙니다.
- 취소 요청을 편집 큐에서 분리하고 해당 작업을 시작한 MCP 연결만 취소할 수 있도록 했습니다. 실제 호스트의 취소 지원 범위를 유지합니다.
- 사용자 지정 폴더에 설치한 실행기가 자기 설치 위치를 인식합니다. 명시적인 `--target`이 우선하며, 소스에서 실행할 때에는 대상 폴더를 지정합니다.
- 한국어·영어 설치, 업데이트, 오류 복구, 검증 안내를 갱신했습니다.
- 자동 검사: Python 28개, Node 22개. 실제 Adobe 앱 내부의 편집·저장·출력은 별도 검증이 필요합니다.

### English

- Integrates resumable installation, independent Premiere observations/waits and strict existing-token validation from the supplied 0.1.1 fix material.
- Fences later edits after an unconfirmed dispatch. Only a terminal result for the exact request on the same panel connection releases that fence; reconnecting or accepting cancellation does not.
- Routes cancellation outside the edit queue and checks that the requesting MCP connection owns the operation. Preserves the host's cancellation limitations.
- Installed launchers recognize their custom installation directory. Explicit `--target` overrides it; source checkouts still require the intended target.
- Updates Korean and English installation, upgrade, recovery and validation guides.
- Automated coverage: 28 Python and 22 Node tests. Actual Adobe editing, saving and rendering still require host testing.

## 0.1.0 — 2026-09-09

Initial public toolkit with four reusable skills, local memory, Adobe adapters/patches, Korean/English guides and 39 automated tests.

로컬 기억, Adobe 어댑터·패치, 스킬 4개, 한국어·영어 안내와 자동 검사 39개를 포함한 최초 공개본입니다. 0.1.1은 별도로 제공된 수정 자료이며 이 저장소의 공개 릴리스로 배포하지 않았습니다.
