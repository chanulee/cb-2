# Bloom 2 처음 설치하기

맥 한 대에서 전부 진행합니다. Jetson에는 모니터와 키보드를 한 번만 연결하면 됩니다.

| 순서 | 어디서 | 할 일 |
| --- | --- | --- |
| [1](#1-jetson에서-한-번만-ssh-켜기) | **Jetson** | 한 줄 붙여 넣고, 나온 주소와 사용자 이름 적기 |
| [2](#2-맥에서-한-줄-설치) | 맥 | 한 줄 붙여 넣고, 묻는 말에 답하기 (30~60분) |
| [3](#3-써-보기) | 맥 | 나무 화면 열고 세션 시작 |

**Jetson에서 이 문서를 보고 있다면 1번만 하면 됩니다.** 나머지는 맥에서 합니다.

## 준비물

- NVIDIA Jetson Orin Nano Super (JetPack의 기본 Ubuntu가 설치된 상태, 인터넷 연결)
- Pond: Waveshare ESP32-S3 Touch AMOLED 1.75
- 데이터 전송이 되는 USB-C 케이블
- 2.4 GHz 대역이 있는 Wi-Fi. 맥, Jetson, Pond가 모두 같은 Wi-Fi에 있어야 합니다.
- (선택) Gemini API 키. [Google AI Studio](https://aistudio.google.com/apikey)에서 만듭니다.

## 1. Jetson에서 한 번만: SSH 켜기

Jetson의 터미널에 아래 한 줄을 붙여 넣습니다. 맥이 Jetson에 접속할 수 있게 됩니다.

```bash
sudo apt update && sudo apt install -y openssh-server && hostname -I && whoami
```

마지막 두 줄이 **주소**와 **사용자 이름**입니다. 예를 들어 이렇게 나옵니다.

```text
192.168.45.31
chanwoo
```

맥에서는 이 둘을 `chanwoo@192.168.45.31` 형태로 입력합니다. 주소가 여러 개 나오면 첫 번째
것입니다. 이후로 Jetson은 만질 일이 없습니다. Jetson은 켜 두고 같은 Wi-Fi에 연결해 두세요.

## 2. 맥에서: 한 줄 설치

맥의 터미널에 붙여 넣습니다.

```bash
curl -fsSL https://raw.githubusercontent.com/chanulee/cb-2/main/mac/install.sh | bash
```

Bloom을 `~/cb-2`에 받고, `bloom` 명령을 추가한 뒤, 아래 다섯 가지를 차례로 묻습니다.

| 단계 | 묻는 것 | 걸리는 시간 |
| --- | --- | --- |
| 1. Jetson | `사용자@주소` (1번에서 적어 둔 것). SSH 키가 없으면 만들어서 Jetson에 복사합니다. 이때 Jetson 비밀번호를 한 번 입력합니다. | 1분 |
| 2. Garden과 모델 | 설치할지. Jetson의 sudo 비밀번호를 묻습니다. Jetson에 [Jetson Server](https://github.com/chanulee/jetson-server)가 없으면 먼저 설치합니다. 이때 짧은 메뉴와 채팅 비밀번호를 묻습니다. | 30~60분 (컴파일, 다운로드) |
| 3. 언어 모델 | Gemini를 쓸지. 쓴다면 API 키를 붙여 넣습니다(화면에 보이지 않음). | 1분 |
| 4. Pond | USB-C로 맥에 꽂혀 있으면 플래시할지. Wi-Fi 이름과 비밀번호를 묻습니다. | 2분 |
| 5. 점검 | 묻지 않습니다. Pond가 하는 일을 순서대로 흉내 내 봅니다. | 1분 |

중간에 멈춰도 됩니다. `bloom setup`을 다시 실행하면 끝난 단계는 건너뜁니다.

## 3. 써 보기

```bash
bloom open tree.html
```

나무 화면에서 **+ new branch**를 누르면 Pond에 첫 질문이 뜹니다. Pond가 아직 없으면
대시보드의 브라우저 Pond를 씁니다. 옆의 Garden 화면에서 가지를 누르고, Pond를 집고, 말하고, 숨 쉬는 순서를 한 단계씩 따라갑니다 (`bloom open pond.html`도 그곳으로 갑니다).

질문이 이상하다 싶으면 브라우저 Pond의 **Strange question**을 누릅니다. 그 질문은 표시가
남아 나중에 모델을 학습시킬 때 빠집니다. (Pond 기기에는 이 버튼이 아직 없습니다.)

## Jetson에서 직접 켜고 끄기

Jetson에 SSH로 접속했거나 모니터가 연결돼 있으면 Jetson의 `bloom` 명령을 씁니다. 데스크톱이
없는 headless 상태에서도 똑같습니다.

```bash
bloom on        # Garden, 음성 인식, LLM 켜기
bloom off       # 모두 끄고 메모리 비우기
bloom boot on   # Jetson이 켜질 때 Bloom도 켜기
bloom update    # Bloom 최신 릴리스 설치
```

LLM과 Jetson 자체(전원, SSH, Hub 웹사이트)는 Jetson Server가 맡습니다. `llm status`,
Jetson Control 앱, 또는 `http://<jetson>.local/`(Jetson Hub)에서 봅니다.

## 구조

```text
맥 ── SSH ───────────▶ Jetson        설치, 배포, 켜기/끄기(bloom on/off), 설정, API 키 전달
맥 ── HTTP :8775 ────▶ Garden        상태, 점검, 펌웨어 올리기
맥 ── USB-C ─────────▶ Pond          첫 플래시 (한 번)
Pond ── HTTP :8775 ──▶ Garden        hello, 음성, 세션, 펌웨어 받기 (OTA)
Garden ── 내부 ──────▶ whisper       음성 → 글자 (항상 Jetson 안에서)
Garden ── 내부/HTTPS ▶ 언어 모델      Jetson Server의 llama-server, 또는 Gemini API
```

## Gemini를 쓸 때 알아둘 것

- 키는 맥에 저장되지 않습니다. SSH의 표준 입력으로 Jetson에 건너가
  `~/.config/bloom/garden.json`에 본인만 읽을 수 있게 저장됩니다. 명령줄과 셸 기록에도 남지
  않습니다.
- 말한 내용이 **글자로** Google에 전송됩니다. 음성은 나가지 않습니다. 개발용입니다.
- 모델에 보낸 내용과 받은 답은 전부 Jetson의 `~/.local/share/bloom/calls.jsonl`에 한 줄씩
  쌓입니다. 나중에 로컬 모델을 파인튜닝할 재료입니다. `bloom backup`으로 맥에 가져옵니다.

| 명령 | 하는 일 |
| --- | --- |
| `bloom key` | 키를 붙여 넣고 Gemini로 전환 |
| `bloom key --remove` | 키를 지우고 로컬 모델로 복귀 |
| `bloom model` | 지금 쓰는 모델 보기 |
| `bloom model local` / `bloom model gemini` | 키는 그대로 두고 전환 |
| `bloom model gemini gemini-3.5-flash-lite` | Gemini 모델 바꾸기 |

## 자주 쓰는 명령

| 명령 | 하는 일 |
| --- | --- |
| `bloom status` | 모델, 접속한 Pond, 펌웨어, 마지막 턴, 쌓인 기록 수 |
| `bloom check` | Garden과 Pond 사이 전 과정을 점검 |
| `bloom deploy` | 맥에서 고친 코드를 Jetson에 복사하고 재시작 |
| `bloom logs -f` | Garden 로그 |
| `bloom stop` / `bloom start` | Bloom 끄기 / 켜기. Jetson의 `bloom off` / `bloom on`과 같고, LLM도 함께 꺼지고 켜집니다 |
| `bloom fw flash` | Pond 첫 플래시 (USB-C) |
| `bloom fw build` 후 `bloom fw publish` | 펌웨어를 빌드해 Wi-Fi로 Pond에 배포 |

전체 목록은 [`mac/README.md`](mac/README.md)(영어)에 있습니다.

## 막혔을 때

| 증상 | 해 볼 것 |
| --- | --- |
| Jetson 주소를 모름 | `bloom find`. Ubuntu OpenSSH로 답하는 기기가 Jetson입니다. |
| "No Garden answers" | `bloom start`, 그래도 안 되면 `bloom logs` |
| 모델이 "missing" | `bloom start`로 켜고, 그래도 안 되면 `bloom install`을 다시 실행. 끝난 단계는 건너뜁니다. |
| Gemini 오류 | `bloom status`의 마지막 턴에 API가 보낸 문장이 그대로 나옵니다. 모델 이름이 문제면 `bloom model gemini <이름>`. |
| Pond가 "Looking for Garden..." | 공유기가 mDNS를 막는 경우입니다. `bloom fw flash --garden`으로 Jetson 주소를 Pond에 써 넣습니다. |
| Pond가 USB에서 안 보임 | 옆면 BOOT 버튼을 누른 채 케이블을 꽂습니다. 충전 전용 케이블인지도 확인합니다. |

맥 없이 Jetson에서 직접 설치하는 방법은 [`README.ko.md`](README.ko.md)에 있습니다.
