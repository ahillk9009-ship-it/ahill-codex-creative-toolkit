# Adobe 연결

[한국어](ADOBE.md) | [English](en/ADOBE.md) | [README](../README.md)

앱 설치, 패널 설치, MCP 등록, 호스트 연결, 실제 편집 성공은 각각 확인해야 합니다. 이 도구는 Adobe 구독이나 설치 파일을 제공하지 않습니다.

## Premiere Pro 1.14.5 공유 어댑터

원본: [premiere-pro-mcp](https://github.com/leancoderkavy/premiere-pro-mcp).
이 저장소의 어댑터는 **MCP 패키지 1.14.5**의 내부 API를 사용하므로 버전을 고정했습니다. Adobe 앱 버전 번호와 다릅니다.

```powershell
$codexRoot = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $HOME '.codex' }
$toolkitRoot = Join-Path $codexRoot 'tooling/ahill-toolkit' # 사용자 지정 경로이면 변경
python toolkit.py install --profile adobe --target "$toolkitRoot"
npm ci --prefix "$toolkitRoot/adobe/premiere" --ignore-scripts --no-audit --no-fund
```

원본 프로젝트 안내에 따라 호환되는 Premiere와 CEP/UXP 패널을 설치합니다.
다운로드한 패키지의 UXP 개발 로드 폴더는 아래와 같습니다.

```powershell
$pluginRoot = Join-Path $toolkitRoot 'adobe/premiere/node_modules/premiere-pro-mcp/uxp-plugin'
python "$toolkitRoot/toolkit.py" patch premiere --plugin-dir "$pluginRoot" --dry-run
python "$toolkitRoot/toolkit.py" patch premiere --plugin-dir "$pluginRoot"
python "$toolkitRoot/toolkit.py" mcp premiere --target "$toolkitRoot"
```

Adobe UXP Developer Tools에서 **수정한 `$pluginRoot/manifest.json`**을 등록·로드합니다. 다른 경로에 설치된 패널을 사용하는 경우에는 실제 로드하는 경로에 패치를 적용해야 합니다. 이미 수정했거나 다른 버전인 파일은 자동으로 덮어쓰지 않습니다.

MCP 등록은 `ahill_premiere` 항목을 추가합니다. 기존 `premiere-pro` 서버가 있다면 같은 도구를 이중으로 활성화하지 않도록 본인이 사용할 경로를 선택하세요. 이 명령은 기존 서버를 끄거나 바꾸지 않습니다.

첫 연결:

1. Codex를 다시 시작합니다. Premiere에서 수정한 UXP 패널을 엽니다.
2. 패널 URL은 기본 `ws://127.0.0.1:7788/uxp`입니다.
3. 본인 PC의 `$toolkitRoot/private/premiere.json`을 텍스트 편집기로 열어 생성된 token을 패널에 직접 입력합니다. 이 파일은 공유하거나 로그에 복사하지 않습니다.
4. Connect를 누르고 Codex의 연결·프로젝트 조회 도구로 실제 응답을 확인합니다.

다른 포트가 필요하면 최초 등록 시 `--port 17788`과 같이 지정하고 패널 URL도 맞춥니다. 이미 생성된 페어링 설정의 포트가 다르면 자동 변경하지 않습니다. 공유 서버는 필요할 때 숨겨진 로컬 프로세스로 시작하며, Codex 작업 하나가 끝나도 다른 작업의 연결을 유지하도록 남아 있습니다. 제거할 때는 이 설치 경로의 `service.mjs`를 실행한 프로세스인지 확인한 뒤 종료하세요.

### 공유 연결이 해결하는 것

MCP 프로세스마다 패널 포트를 따로 차지하던 문제를 하나의 인증된 loopback 서비스로 해결합니다. 편집 명령은 순서대로 전달하고, 명시적으로 허용한 상태·기능 조회와 이벤트·준비 완료 대기는 별도로 처리합니다. 알 수 없는 명령은 계속 순서대로 처리합니다. 끊어진 연결은 다시 연결하며, 중간에 끊긴 편집 명령을 자동 재실행하지 않습니다.

다만 여러 명령으로 구성된 편집 작업 전체가 하나의 트랜잭션이 되지는 않습니다. 여러 작업이 같은 시퀀스를 동시에 편집한다면 담당 범위를 나누어야 합니다. 타임아웃이 났더라도 명령이 이미 반영됐을 수 있으므로 현재 상태를 먼저 조회하세요.

### 타임아웃과 취소 (v0.1.2)

편집 명령을 보낸 뒤 응답이 타임아웃되거나 연결이 끊겨 완료 여부를 알 수 없으면 후속 편집은 `UXP_STATE_UNCERTAIN`으로 거부됩니다. 상태 조회·이벤트 대기는 계속 사용할 수 있으며, 실패하거나 거부된 편집을 자동으로 다시 실행하지 않습니다. 알 수 없는 명령도 편집 큐와 같은 보호를 받습니다.

동일 패널 연결에서 해당 요청의 확정된 결과가 늦게 도착하면 차단이 해제됩니다. 단순 재접속, 다른 요청의 결과, 취소 접수 응답만으로는 해제되지 않습니다. 결과가 유실됐다면 먼저 Premiere의 실제 상태와 저장 여부를 확인하고, Premiere를 완전히 종료한 다음 이 설치 경로의 `service.mjs` 프로세스를 종료·재시작하세요. 서비스 식별이 어렵다면 모든 작업을 저장한 뒤 Windows를 재시작할 수 있습니다. 실제 호스트 작업이 남아 있는 상태에서 서비스만 재시작해 차단을 우회하지 마세요.

`operation.cancel`은 일반 편집 큐를 기다리지 않지만, 대상 요청을 시작한 동일 MCP 연결만 보낼 수 있습니다. 다른 연결의 요청은 `UXP_CANCEL_FORBIDDEN`으로 거부됩니다. 호스트가 취소를 접수해도 원래 작업의 종료 응답을 기다립니다. Premiere가 이미 취소 불가능한 호스트 호출에 들어갔다면 `host_call_not_cancellable` 등의 원래 사유를 반환하며 강제 중단을 약속하지 않습니다. 이 어댑터는 별도의 Codex 취소 버튼을 추가하지 않습니다.

현재 연결·복구 상태를 읽기 전용으로 확인하려면:

```powershell
$env:AHILL_PREMIERE_SETTINGS = Join-Path $toolkitRoot 'private/premiere.json'
node "$toolkitRoot/adobe/premiere/launcher.mjs" --check
```

`recoveryRequired: true`이면 상태 조회가 성공해도 편집 차단이 남아 있다는 뜻이며 종료 코드는 1입니다. 기존 연결이 없으면 이 명령은 해당 설치의 공유 서비스를 시작할 수 있습니다. 업데이트 후에는 기존 서비스가 새 코드를 읽도록 재시작해야 합니다.

## FCP7 XML 왕복 1차 가편 (v0.1.4)

대량 컷·무음 제거·빈칸 닫기를 MCP 편집 루프 대신 로컬에서 한 번에 계산합니다(아래 명령은 툴킷 루트 기준). 프리미어에서 대상 시퀀스만 **Final Cut Pro XML**로 내보낸 뒤, `scripts/premiere_xml_cut.py`로 새 XML을 만들고 다시 불러옵니다. MCP는 XML 내보내기(`export_as_fcp_xml`)·가져오기(`import_fcp_xml`) 두 번만 쓰고, 효과·자막·최종 출력은 기존 `ahill_premiere` 경로로 이어갑니다.

```bash
# 1) 시퀀스 상태와 유실 위험 확인
python scripts/premiere_xml_cut.py --inspect sequence.xml

# 2) 자를 구간(초)으로 결과 미리보기 → 실제 파일 생성
python scripts/premiere_xml_cut.py sequence.xml --output sequence_cut.xml \
  --cut-ranges "12.4-13.1,40.2-41.9" --dry-run
python scripts/premiere_xml_cut.py sequence.xml --output sequence_cut.xml \
  --cut-ranges "12.4-13.1,40.2-41.9"

# 프레임 단위, 남길 구간만 지정, JSON 구간 파일
python scripts/premiere_xml_cut.py sequence.xml --output sequence_cut.xml \
  --keep-ranges "0-72,120-480" --unit frame
python scripts/premiere_xml_cut.py sequence.xml --output sequence_cut.xml \
  --ranges-file ranges.json
```

`ranges.json`은 `{"unit": "sec|frame", "ranges": [[시작, 끝], ...]}` 또는 `{"unit": "frame", "keep": [...]}`, `{"cut": [...]}` 형식입니다. 초 값은 가장 가까운 정수 프레임으로 반올림합니다.

- `--inspect`는 해상도, `rate`(`timebase`, `ntsc`), 총 길이, 비디오·오디오 트랙/클립 수와 함께 모션 그래픽(`.mogrt`), Time Remap, 복합 이펙트, 중첩 시퀀스, 멀티캠, 조정 레이어, 트랜지션을 JSON 경고로 보고합니다.
- 원본 XML은 절대 덮어쓰지 않습니다. 출력이 이미 있으면 `--overwrite` 없이는 중단하고, 시퀀스 이름에는 `--suffix`(기본 `_cut`)가 붙어 재임포트 시 기존 시퀀스와 구분됩니다.
- `timebase`/`ntsc`와 `<file id>`, `<pathurl>`(Windows 경로·한글 파일명의 퍼센트 인코딩 포함)을 그대로 보존하고, 모든 계산은 정수 프레임으로 합니다. 비디오·오디오 트랙이 같은 타임라인 매핑을 쓰므로 컷 지점의 싱크가 밀리지 않습니다. 링크드 클립의 `<link>`는 새 클립 ID로 다시 묶고, 짝을 찾지 못한 조각은 링크 없이 정확한 위치에 남깁니다.
- **효과·`.mogrt`·색보정을 얹은 뒤에는 왕복하지 마세요.** 이 스크립트는 1차 가편 전용입니다. 효과가 있는 시퀀스를 내보내면 Premiere가 Translation Report 창을 띄울 수 있으며, 닫은 뒤에 MCP 명령이 진행됩니다.
- 가변 속도·프리즈·역재생 Time Remap 클립을 가로지르는 컷은 클립 이름과 함께 거부됩니다. 해당 클립을 피해서 자르거나 MCP 단계에서 처리하세요. 컷 구간에 걸친 트랜지션·마커는 삭제되고 요약에 개수로 표시됩니다.
- `--inspect`에 `mixed_rate` 경고가 나오면 클립 프레임레이트가 시퀀스와 다릅니다. 컷 지점의 1프레임 밀림을 피하려면 해당 소스를 시퀀스 레이트로 맞춘 뒤 내보내세요. VFR 휴대폰 원본도 XML 내보내기 전에 CFR로 변환하는 편이 안전합니다.

## After Effects

[after-effects-mcp](https://github.com/JUNKDOGE-JOE/after-effects-mcp)의 설치 안내로 패널을 설치합니다. 설치된 `host/stdio-shim.js`의 실제 경로를 등록합니다.

```powershell
python toolkit.py mcp aftereffects --script "<installed-ae-panel>/host/stdio-shim.js"
```

실제 경로로 `<installed-ae-panel>`을 바꿉니다. 일반적인 ae-mcp 패널은 11488 포트를 사용하며, 별도 ae-cli 패널의 8080 연결과 독립적입니다. `ae_status`에서 호스트 상태를 확인하고, JSX 실행 전에 서버가 제공하는 실행 안내를 읽습니다. 네이티브 고유 기능은 별도 지원 여부를 확인합니다.

## Photoshop Full MCP 2.0.1

[photoshop-full-mcp](https://github.com/muhwagwa0112/photoshop-full-mcp)의 릴리스 및 설치 도구를 사용합니다. 서버와 UXP 패널을 설치하고 원본 안내대로 직접 페어링합니다.

등록이 이미 끝났으면 추가 등록은 필요 없습니다. 수동 등록이 필요한 경우 원본 설치 메타데이터에서 Node 서버의 실제 진입 파일을 확인합니다.

```powershell
python toolkit.py mcp photoshop --script "<installed-runtime>/<server-entry>.js"
python toolkit.py patch photoshop --plugin-dir "<loaded-uxp-plugin-folder>" --dry-run
python toolkit.py patch photoshop --plugin-dir "<loaded-uxp-plugin-folder>"
```

꺾쇠 안 값은 본인 설치 경로로 바꿉니다. 패치는 원본 2.0.1 파일 해시가 맞을 때만 적용됩니다. `SubtleCrypto`/`TextEncoder`가 없는 UXP에서 HMAC 검증을 수행하도록 수정하며, 인증·서버 ID·페어링 검증을 유지합니다. 폴더 선택 취소 처리도 포함합니다.

Photoshop을 다시 열고 실제 호스트, 문서 상태, 레이어 생성, 미리보기 및 테스트 파일 내보내기를 확인하세요. 다른 버전에서 이 패치가 필요한지는 확인되지 않았습니다.

## 설정 보존

등록기는 `config.toml`을 TOML로 파싱하고 추가 결과를 다시 검증합니다. 기존 바이트와 주석은 유지하고 `.ahill-backup-*` 사본을 만듭니다. 같은 이름의 다른 설정이 있으면 중단합니다. MCP 설정 형식은 [OpenAI 공식 문서](https://learn.chatgpt.com/docs/extend/mcp?surface=cli)를 따릅니다.
