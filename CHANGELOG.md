# Changelog / 변경 이력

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
