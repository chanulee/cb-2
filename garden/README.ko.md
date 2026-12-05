[English](README.md) | **한국어**

# Garden

Bloom 2의 Jetson 쪽 프로그램이고, [Jetson Server](https://github.com/chanulee/jetson-server) 위에서
도는 앱입니다. Ubuntu에 기본으로 들어 있는 파이썬만 있으면 됩니다. 음성 인식(`whisper-server`)은
Garden의 자식 프로세스이고, 언어 모델은 Jetson Server의 `llama-server`를 Garden이 켜져 있는 동안
빌려 씁니다([`bloom_garden/jetson.py`](bloom_garden/jetson.py)).

## 평소 사용

| 이렇게 하면 | 이렇게 됩니다 |
| --- | --- |
| `bloom on` (또는 바탕화면의 **Bloom Garden** 더블클릭) | Garden과 음성 인식을 켜고, Jetson Server를 통해 LLM을 올립니다 |
| `bloom off` (또는 아이콘 오른쪽 클릭 후 "Turn Bloom off") | 모두 끄고 LLM을 돌려줘서 메모리를 비웁니다 |
| `bloom boot on` | Jetson이 켜질 때마다 Bloom도 켭니다. headless에서도 됩니다 |
| `python3 -m bloom_garden --mock` | 모델 없이 정해진 답으로 실행합니다. Pond 테스트용입니다 |

대시보드(<http://localhost:8775>)에서는 모델이 올라왔는지, 어떤 Pond가 접속했는지,
Garden이 보관 중인 펌웨어, 최근 턴과 소요 시간을 볼 수 있습니다. 텍스트 상자에
글을 넣으면 Pond 없이 한 턴을 돌리고 한 단어씩 표시되는 모습을 미리 볼 수
있습니다.

## 설정

`~/.config/bloom/garden.json`은 처음 시작할 때 만들어집니다. 바꾸고 싶은 키만
적으면 되고, 기본값은 [`bloom_garden/config.py`](bloom_garden/config.py)에
있습니다.

```json
{
  "wpm": 300,
  "language": "en",
  "llm": { "model": "gemma-4-E2B-it-Q4_K_M.gguf" },
  "firmware": { "auto_install": false }
}
```

모델에 주는 지시문을 바꾸려면 [`bloom_garden/system_prompt.txt`](bloom_garden/system_prompt.txt)를
`~/.config/bloom/system_prompt.txt`로 복사한 뒤 복사본을 고치세요. 바꾼 뒤에는
`bloom restart`를 실행해야 합니다.

`llm.model`은 Jetson Server 모델 폴더의 파일 이름입니다(`llm models`로 목록 확인). 비워 두면
Qwen3.5-4B, Gemma 4 E2B 중 있는 것을 순서대로 씁니다. 컨텍스트 크기는 Jetson Server 설정입니다
(`llm ctx`). `llm.provider`는 `jetson-server`(기본), `gemini`, 또는 다른 프로그램이 `llm.url`에서
돌리는 OpenAI 호환 서버를 쓰는 `local`(`mac/bloom local`)입니다.

Garden은 `whisper.cpp/build/bin/whisper-server`와 그 모델을 `~/.local/share/bloom`,
`$BLOOM_SCRATCH_DIR`, `~/.gemini/antigravity/scratch`(이전 `archive/garden/g4q4-setup`의 위치)
순서로 찾습니다. 8091 포트에서 이미 서버가 응답하고 있으면 새로 띄우지 않고 그 서버를 씁니다.

## 개발

```bash
cd garden
python3 -m unittest discover -s tests -v    # 모델, GPU, 네트워크가 없어도 됩니다
python3 -m bloom_garden --mock --open
```

- `bloom_garden/pipeline.py` 한 턴 처리: PCM → whisper.cpp → llama.cpp → 이벤트
- `bloom_garden/server.py` HTTP 경로 ([`../PROTOCOL.md`](../PROTOCOL.md))
- `bloom_garden/services.py` whisper-server, mDNS 알림, LLM 요청
- `bloom_garden/jetson.py` 켜질 때 Jetson Server의 LLM을 빌리고 꺼질 때 돌려주기
- `bin/bloom` Jetson의 `bloom` 명령: systemd unit, 켜기/끄기, 부팅 시 시작, 업데이트
- `bloom_garden/firmware.py` Garden이 내주는 Pond 펌웨어 파일
- `bloom_garden/static/index.html` 대시보드
