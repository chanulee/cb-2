[English](README.md) | **한국어**

# Bloom 2

Bloom 2는 [Cognitive Bloom](https://mapprojectoffice.com/work/cognitive-bloom/)의
후속작으로, 짧은 자기 성찰 의식을 위한 기기입니다. 작고 둥근 휴대 기기의 버튼을
누르고 지금 마음에 있는 것을 말합니다. 집에 있는 컴퓨터가 그 말을 1인칭 생각 한
줄과 질문 하나로 바꾸고, 휴대 기기가 그것을 한 단어씩 보여줍니다. 어떤 데이터도
집 네트워크 밖으로 나가지 않습니다.

| | Pond | Garden |
| --- | --- | --- |
| 하드웨어 | Waveshare ESP32-S3 Touch AMOLED 1.75 | NVIDIA Jetson Orin Nano Super Developer Kit |
| 역할 | 버튼, 마이크, 한 단어씩 보여주는 화면 | 음성 인식, 질문, 펌웨어 업데이트. 언어 모델은 [Jetson Server](https://github.com/chanulee/jetson-server)에서 돌아감 |
| 코드 | [`pond/`](pond/README.ko.md) (ESP-IDF, C++) | [`garden/`](garden/README.ko.md) (파이썬 표준 라이브러리) |

## 설치

**처음이라면 [설치 매뉴얼 (SETUP.ko.md)](SETUP.ko.md)을 따라 하세요.** Jetson에서 한 줄, 맥에서 한 줄입니다.

| 어디서 | 붙여 넣을 것 |
| --- | --- |
| Jetson 터미널 (한 번) | `sudo apt update && sudo apt install -y openssh-server && hostname -I && whoami` |
| 맥 터미널 | `curl -fsSL https://raw.githubusercontent.com/chanulee/cb-2/main/mac/install.sh \| bash` |

아래는 맥 없이 Jetson에서 직접 설치하는 방법입니다.

두 기기, 데이터 전송이 되는 USB-C 케이블, 2.4 GHz 대역이 있는 Wi-Fi가 필요합니다.
Jetson은 기본 Ubuntu 데스크톱(JetPack)이 설치되어 있고 인터넷에 연결되어 있어야
합니다.

**1. Jetson에서 터미널을 열고 아래 한 줄을 붙여 넣습니다.**

```bash
curl -fsSL https://raw.githubusercontent.com/chanulee/cb-2/main/install.sh | bash
```

여덟 단계를 차례로 진행합니다. 시스템 패키지, [Jetson Server](https://github.com/chanulee/jetson-server)와
Qwen3.5-4B 모델(2.7 GB, Jetson Server가 아직 없을 때만), CUDA와 스왑, whisper.cpp와
`base.en` 모델, `bloom` 명령과 서비스, 바탕화면 아이콘(데스크톱이 있을 때만),
Pond 펌웨어, Bloom 켜기 순서입니다. Jetson Server 설치 프로그램이 짧은 메뉴를
보여 주고 채팅 비밀번호를 묻습니다. 처음 실행하면 30분에서 60분이 걸리는데, 거의
전부 컴파일과 다운로드 시간입니다. 이미 끝난 단계는 건너뛰므로 다시 실행해도 됩니다.

**2. "Connect the Pond"라는 안내가 나오면 Pond를 Jetson에 꽂고 Enter를 누릅니다.**

Jetson이 연결된 Wi-Fi를 기본값으로 제시하고, 펌웨어와 Wi-Fi 비밀번호를 Pond에
써 넣은 뒤 Pond를 재시작합니다. 케이블 연결은 이때 한 번만 합니다. 이후 펌웨어는
Wi-Fi로 받습니다.

**3. Pond를 뽑고 사용합니다.** **Speak**(또는 옆면의 BOOT 버튼)를 누르고 말한 뒤
**Done**을 누릅니다. 답이 화면에 한 단어씩 나타납니다.

## Bloom 켜고 끄기

데스크톱이 있든 없든 똑같이 동작합니다. SSH로 접속해서도, headless로 부팅한 Jetson에서도,
바탕화면 아이콘으로도 됩니다.

| Jetson에서 | 하는 일 |
| --- | --- |
| `bloom on` | Garden과 음성 인식을 켜고, Jetson Server를 통해 LLM을 올립니다 (10~30초) |
| `bloom off` | 모두 끄고 LLM을 돌려줍니다. 메모리가 다시 비워집니다 |
| `bloom status` | Garden, LLM, 음성 인식, 부팅 시 시작, 버전 |
| `bloom boot on` | Jetson이 켜질 때 Bloom(과 LLM)도 켜집니다. 아무도 로그인하지 않아도 됩니다 |
| `bloom update` | Bloom 최신 릴리스를 설치합니다 (`bloom update check`는 확인만) |
| `bloom logs -f` | Garden 로그 |

바탕화면의 **Bloom Garden** 아이콘은 `bloom on`을 실행하고 대시보드를 엽니다. 오른쪽
클릭하면 "Turn Bloom off"가 있습니다. 맥에서는 `mac/bloom start`, `mac/bloom stop`입니다.

## Jetson Server 위의 Bloom

[Jetson Server](https://github.com/chanulee/jetson-server)는 Bloom이 올라가는 플랫폼입니다.
LLM(GPU의 llama.cpp), 80번 포트의 Jetson Hub, 전원·SSH·Tailscale 설정, 자체 업데이트를
맡습니다. `llm`, Jetson Control, Hub로 관리합니다. Bloom은 그 위의 앱이고, Jetson Server의
도구들이 쓰는 함수를 그대로 부릅니다(`garden/bloom_garden/jetson.py`).

- **메모리에 모델은 하나.** Bloom에는 자체 llama-server가 없습니다. `bloom on`은 Jetson
  Server에 LLM을 빌립니다. 다른 모델이 설정돼 있으면 Bloom의 모델로 바꾸고, 꺼져 있으면
  켭니다. `bloom off`는 정확히 그만큼 되돌립니다. Bloom이 켠 경우에만 LLM을 끄고, 이전
  모델 설정을 복원합니다. Jetson Server의 *쉴 때 내리기*도 그대로 동작합니다.
- **포트.** Jetson Server는 자기 포트를 그대로 씁니다: 80(Hub), 8080(LLM, localhost만),
  8765(MCP), 8766(채팅 로그인). Bloom은 8775(Garden)와 8091(음성 인식, localhost만)을 씁니다.
- **메모리.** Bloom이 꺼져 있으면 쓰지 않습니다. 켜져 있으면 Garden(작은 파이썬 프로세스),
  `base.en` whisper-server, 그리고 가장 큰 LLM(Qwen3.5-4B 약 3 GB)입니다. 그동안 Jetson
  Server에서 다른 모델을 함께 돌리지 마세요.
- **Jetson Hub와 Jetson Control에 표시.** `bloom`이 `~/.config/jetson-server/apps.d/bloom.json`을
  씁니다(`bloom on`, `bloom update`, 설치 때마다). Hub의 서버 목록에 "Bloom: 켜짐/꺼짐" 줄이 생기고,
  Jetson Control의 **Apps** 페이지에서 켜기/끄기, 부팅 시 시작, 버전, 재시작, 업데이트, 로그와 Bloom 설정
  (모델, 분당 단어 수, 쉼, 첫 문장, 세션 길이, 모델 호출 기록, Pond 자동 업데이트)을 관리합니다.
  `bloom app info|set|run`(`garden/bloom_garden/app_settings.py`)으로 읽고 바꾸며, 설정은
  `~/.config/bloom/garden.json`에 저장되어 Bloom을 다음에 켤 때부터 적용됩니다.
- **업데이트**는 Jetson Server와 같은 방식입니다. 릴리스는 `v1.2.3` 형식의 git 태그이고
  (`pond-v1.2.3` 태그는 Pond 펌웨어), 첫 태그가 생기기 전에는 `main`의 새 커밋이 업데이트입니다.
  `bloom update`는 fast-forward만 하고, `~/cb-2`의 파일이 수정돼 있으면 아무것도 바꾸지 않고
  멈춥니다. Jetson Server는 따로 업데이트합니다(Jetson Control > Updates, `llm update`).
  릴리스하기: `main`에 머지한 뒤 `git tag v0.3.0 && git push origin v0.3.0`.

## 맥에서 관리하기

같은 Wi-Fi에 있는 맥에서 `bloom` 명령으로 Jetson과 Pond를 설치, 배포, 시작, 점검합니다.
SSH를 씁니다. 처음 설치는 [`SETUP.ko.md`](SETUP.ko.md), 명령 전체는 [`mac/README.md`](mac/README.md)(영어)를
보세요. 개발 중에는 로컬 모델 대신 Gemini API를 쓸 수 있고, 그때는 말한 내용이 글자로 집
네트워크 밖으로 나갑니다.

## 한 세션이 진행되는 과정

Garden 화면에서 `http://<jetson>.local:8775/tree.html`을 열고 가지 하나를 누르거나
**+ new branch**를 누릅니다. 그 뒤 세션은 Pond에서 진행됩니다.

1. Pond가 첫 질문을 보여 줍니다. 말합니다.
2. Garden이 받아 적는 동안 Pond가 8초 동안 호흡합니다. 그 뒤 내가 한 말에서 뽑은
   구절 서너 개를 보여 줍니다. 하나를 누르면 그것이 Focus입니다.
3. Garden이 그 Focus에 대해 내 목소리로 질문을 하나씩 합니다. 답이 구체적일수록
   화면 둘레의 고리가 찹니다. 두 번에서 네 번 주고받은 뒤 고정 질문 "What if the
   exact opposite of what I just said were true?"가 나오고, 전에 온 적 있는 가지라면
   지난번 마무리 문장이 그대로 나옵니다.
4. 내 말 한 문장으로 마무리합니다. 말한 그대로 저장되어 가지의 새 잔가지가 됩니다.

각 단계의 규칙은 [`interaction-v2/README.md`](interaction-v2/README.md)에 있습니다.
**Pond 펌웨어는 아직 세션을 진행하지 못합니다.** 그때까지는 브라우저에서 도는 Pond를
씁니다: 대시보드(`http://<jetson>.local:8775/`)의 Pond in the browser가 세션 전체를 한 단계씩 보여 줍니다. 펌웨어는 아래의 자유 턴만 합니다.

## 한 턴이 진행되는 과정

```text
Pond                                   Garden (Jetson)
────                                   ───────────────
Speak를 누르고 말한 뒤 Done
16 kHz 모노 PCM  ── POST /api/turn ──▶ whisper.cpp  (음성 인식, GPU)
                                       llama.cpp    (Jetson Server의 언어 모델, 스트리밍, GPU)
한 단어씩 표시  ◀── 답의 조각마다 ──── {"type":"delta","text":" What"} ...
                    JSON 한 줄
```

- **서로 찾기.** Garden이 mDNS(avahi)로 `_bloom._tcp` 서비스를 알립니다. Pond가
  이 서비스를 질의하므로 IP 주소를 입력하지 않습니다. 공유기가 mDNS를 막는
  경우에는 Pond 설정에서 주소를 직접 입력할 수 있습니다.
- **통신 규약.** 8775번 포트의 일반 HTTP입니다. 한 턴에 요청 하나를 보내고,
  모델이 글자를 만드는 대로 줄 단위 JSON으로 응답합니다. 자세한 내용은
  [`PROTOCOL.md`](PROTOCOL.md)(영어)에 있고, `curl`로 직접 호출해 볼 수 있습니다.
- **한 단어씩 표시(wordstream).** RSVP 속독 방식으로, 분당 270단어 속도로 한 번에
  한 단어만 보여줍니다. 단어마다 가운데보다 약간 왼쪽의 글자 하나를 강조하고, 그
  글자를 항상 화면 정중앙에 그리므로 눈을 움직일 필요가 없습니다. 문장이 끝나는
  단어는 2.2배, 쉼표가 붙은 단어는 1.5배, 긴 단어는 1.3배 더 오래 보여줍니다.
- **업데이트.** Garden은 Pond 펌웨어 파일 하나를 보관합니다. 대시보드에서
  **Update Ponds now**를 누르면 각 Pond에 신호가 가고, 다른 빌드를 쓰고 있는
  Pond는 Garden의 파일을 여분 플래시 영역에 받아 그 빌드로 재시작합니다. 새
  빌드가 Wi-Fi에 연결되기 전에 죽으면 부트로더가 이전 빌드로 되돌립니다.

## 기본값과 바꾸는 곳

| 항목 | 기본값 | 바꾸는 곳 |
| --- | --- | --- |
| 언어 모델 | Jetson Server의 `llama-server`에서 돌리는 Qwen3.5-4B Q4_K_M | `~/.config/bloom/garden.json`의 `llm.model`(Jetson Server 모델 폴더의 파일), 설치할 때 `BLOOM_LLM=gemma`, 컨텍스트 크기: `llm ctx` |
| 호흡 시간 | 최소 8초 | `garden.json`의 `breath_seconds` |
| 음성 인식 | `whisper-server`로 돌리는 `ggml-base.en` | `garden.json`의 `stt`, `language` |
| 모델에 주는 지시문 | 1인칭 내면의 목소리, 질문 하나, 45단어 이내 | `~/.config/bloom/system_prompt.txt` |
| 읽기 속도 | 분당 270단어 | `garden.json`의 `wpm` |
| 대화 기억 | 최근 6번의 주고받음, 20분 동안 조용하면 잊음 | `history_turns`, `session_idle_minutes` |
| 펌웨어 업데이트 | "Update Ponds now"를 누를 때 | `firmware.auto_install: true`로 두면 Pond가 스스로 설치 |

모델 선택은 [`garden/README.md`](garden/README.md#choosing-the-language-model)의 비교
결과를 따랐습니다. Qwen3.5-4B가 가장 구체적인 질문을 썼고, 깊이 들어간 세션과 얕은
세션을 구분했습니다. Jetson에서의 속도는 아직 재지 않았습니다. Gemma 4 E2B가 더 빠른
대안입니다.

## 이번 첫 버전의 한계

- **화면 표시는 영어만 됩니다.** Pond 폰트에 한글 등 라틴 문자가 아닌 글자가 없고,
  기본 음성 모델도 영어 전용입니다. Garden은 모델이 낸 글을 ASCII로 줄여서
  보냅니다.
- **소리 출력이 없습니다.** 답은 읽는 것이고, 음성으로 나오지 않습니다.
- **세션은 Garden과 브라우저 Pond에서만 됩니다.** Pond 펌웨어에는 아직 키워드 화면,
  호흡, 진행 고리가 없습니다.
- **성찰 내용은 Jetson에 저장됩니다.** `~/.local/share/bloom/tree.json`에 끝난 세션의
  전체 대화가 일반 텍스트로 들어갑니다.
- **펌웨어는 CI에서 컴파일만 확인했고 실제 기기에서 돌려보지 않았습니다.**
  [`pond/README.ko.md`](pond/README.ko.md)의 첫 실행 점검 목록을 실제 하드웨어에서
  확인해야 합니다.
- **보안 경계는 집 네트워크입니다.** 같은 Wi-Fi에 있는 누구나 Garden에 요청할 수
  있습니다. 펌웨어 업로드에는 토큰이 필요하고, 대시보드의 제어 버튼은 Jetson
  자체에서만 동작합니다.

## 폴더 구성

```text
install.sh               한 줄 설치의 시작점
garden/install.sh        Jetson에서 실행되는 설치 단계 (Jetson Server를 먼저 설치)
garden/bin/bloom         Jetson의 bloom 명령: on, off, status, boot, update
garden/flash_pond.py     Pond의 첫 USB 플래시, Wi-Fi 정보 포함
garden/launcher/         바탕화면 아이콘 (bloom on/off를 감싼 것)
garden/bloom_garden/     서버, 턴 처리, 음성 인식, 대시보드
garden/bloom_garden/jetson.py   Bloom이 Jetson Server의 LLM을 쓰는 방법
mac/bloom                맥에서 쓰는 도구: 설치, 배포, 상태, 점검, 펌웨어
pond/firmware/           ESP-IDF 프로젝트
pond/publish.sh          펌웨어 빌드를 Garden에 넘기기
PROTOCOL.md              Pond와 Garden 사이의 통신 규약
interaction-v2/          인터랙션 설계를 위한 사용자 여정 메모
archive/                 이전 세대, 참고용으로 보관
```

`archive/`에는 더 이상 개발하지 않는 작업이 들어 있습니다. `v1/`(첫 Pond·Garden
개념 증명), `pony/`(LILYGO T7-S3와 Mac 프로토타입), `garden/g4q4-setup`(Jetson에서의
초기 Gemma 4 설치와 벤치마크)입니다. [`archive/README.md`](archive/README.md)를
보세요.
