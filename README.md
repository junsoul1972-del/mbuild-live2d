# Mbuild_Live2d

전신 일러스트 **한 장**을 Live2D처럼 움직이는 웹 캐릭터로 만드는 [Claude Code](https://claude.com/claude-code) 스킬입니다.

![견본: 시계탑의 태엽지기](docs/preview.webp)

*A Claude Code skill that turns a single full-body illustration into a Live2D-style web puppet: jointed arms, hair and cloth motion, blinking, gaze that follows the mouse, five expressions and a talking mouth. Material art is drawn with the Codex CLI. The docs are in Korean; Claude reads them in any language, so you can ask in yours.*

## 되는 것

- 고개, 몸, 두 팔(어깨·팔꿈치·손목), 무기, 머리카락, 옷자락, 리본이 저마다의 관절로 움직입니다. 다리와 발은 고정합니다
- 눈동자와 고개가 마우스를 따라가고, 눈을 깜빡입니다
- 표정 다섯 가지(기본·기쁨·언짢음·슬픔·놀람)와 말하는 입
- 움직임 강도를 0~200%로 조절하는 막대
- 가만히 있을 때 보이는 곳은 원화 픽셀 그대로입니다. 새로 그린 그림은 가려져 있던 곳과 바뀌는 표정에만 씁니다

## 필요한 것

| | |
|---|---|
| Claude Code 또는 Codex | 스킬을 실행합니다 |
| [Codex CLI](https://github.com/openai/codex) | 재료 그림을 그립니다. 로그인이 필요하고 **본인의 Codex 사용량이 듭니다**(한 명에 11장 안팎) |
| Python 3.10 이상 | 자르기. 처음에 윤곽 모델 약 1GB를 내려받습니다 |
| Node.js 20 이상, Chrome | 재생과 검수 |

## 설치

이 저장소를 `~/.claude/skills/mbuild-live2d`에 내려받고 파이썬 패키지를 설치합니다.

```bash
pip install -r ~/.claude/skills/mbuild-live2d/requirements.txt
```

Claude Code에서 그림을 주고 이렇게 말하면 됩니다.

> 이 전신 그림을 움직이게 해줘

### Codex에서 쓰기

Claude Code 없이 Codex만으로도 됩니다. 프로젝트의 `.agents/skills/mbuild-live2d`에 이 저장소를 내려받고 같은 말로 시키세요. 이때는 스크립트가 주문만 뽑아 주고(`--prompts`) Codex가 그림을 직접 그립니다.

## 견본 보기

Codex 없이 바로 볼 수 있습니다.

```bash
cd player
npm install
npm run dev      # http://127.0.0.1:5199
```

견본을 직접 잘라 보려면 저장소 맨 위에서:

```bash
python scripts/cut.py examples/clockkeeper player/public/rig/clockkeeper
python scripts/face.py examples/clockkeeper player/public/rig/clockkeeper
```

## 어떤 그림이 잘 되나

- **잘 됨:** 서 있는 전신, 두 팔이 몸에서 떨어져 있음, 한 손에 든 무기, 단색 배경, 두 눈이 보이는 얼굴
- **손이 감:** 팔이 몸 앞에서 겹침, 두 손으로 쥔 무기, 허리에 짚은 손, 팔을 감싼 망토
- **안 됨:** 몸을 돌리거나 크게 휘두르는 동작, 눈이 가려진 얼굴의 표정, 음성에 맞춘 입 모양

## 마음에 안 드는 곳 고치기

스킬은 움직이는 첫 결과까지 만들어 줍니다. 확대하면 보이는 작은 흠은 남을 수 있고, 거기서부터는 취향대로 다듬으면 됩니다.

**말로 시키기:** 어디가 어떤지만 말하면 됩니다.

> 왼쪽 어깨가 이상하게 꺾여 / 머리카락을 더 살랑거리게 / 웃는 입을 더 작게

**직접 고치기:**

| 고칠 것 | 방법 |
|---|---|
| 움직이는 폭과 빠르기 | 인물 폴더의 `char.json`에서 `swagger`, `tempo`, `joints` 안의 `armGain`, `hairGain` |
| 파츠가 잘못 나뉜 곳 | `char.json`의 `add`에 그 자리를 다각형으로 적습니다 |
| 관절 자리 | `char.json`의 `joints` |
| 표정 | `char.json`의 `expr`에 입 모양을 적고 그 `fx_` 그림을 지웁니다 |
| 재료 그림이 이상할 때 | 그 그림만 지우고 `prep.py`를 다시 돌립니다. 나머지는 그대로 둡니다 |
| 파츠 그림의 얼룩이나 흐린 곳 | 내보낸 폴더의 `.webp`를 그림 편집기로 고칩니다. 크기는 바꾸지 말고, 다시 자르면 덮어쓰니 맨 마지막에 합니다 |

`char.json`을 고쳤으면 `cut.py`, `face.py` 순서로 다시 돌립니다. 자르기는 그림을 새로 그리지 않아 Codex 사용량이 들지 않습니다. 항목 설명은 `SKILL.md`의 3번과 4번, 증상별 해결은 `references/troubleshooting.md`에 있습니다.

## 다른 도구로 바꿔 쓰기

그림은 Codex로 그리고, 작업 진행은 Claude Code로 만들었습니다. Codex만으로도 원화 한 장에서 새 인물 하나를 끝까지 만들어 봤습니다. 그 밖의 도구는 시험하지 않았으니 필요하면 고쳐서 쓰세요.

**그림 도구(Codex 대신):** `scripts/rigkit.py`에서 두 곳만 고치면 됩니다.

- `codex(name, image, text)`: 바탕 그림 `image`와 주문 `text`를 도구에 넘기고, 결과를 인물 폴더에 `<name>.png`로 저장한 뒤 성공하면 `True`를 돌려줍니다
- `draw_all`: `codex`가 설치돼 있는지 보는 줄

도구는 **그림을 받아서 일부만 고치는 편집**을 할 수 있어야 합니다. 시키지 않은 곳의 위치와 크기가 원화와 같아야 파츠가 맞습니다. 바꾼 뒤에는 `cut.py`와 `face.py`가 알려 주는 「어긋남」이 1px 안쪽인지, 「윤곽 겹침」이 0.9를 넘는지 먼저 보세요.

**작업 진행(Claude Code나 Codex 대신):** 그림을 볼 수 있고 명령을 실행할 수 있는 AI 도구에 `SKILL.md`를 읽히면 됩니다. 그 도구가 그림도 그릴 수 있으면 `--prompts`를 쓰세요. 자르기와 재생기는 일반 파이썬과 웹 코드라 직접 실행해도 됩니다.

## 들어 있는 것

| 위치 | 내용 |
|---|---|
| `SKILL.md` | 만드는 순서와 지킬 것 |
| `references/troubleshooting.md` | 증상별 고치는 법 |
| `scripts/` | 재료 그림(`prep.py`), 자르기(`cut.py`), 뒷머리·뒷자락 메우기(`back.py`), 얼굴 파츠(`face.py`) |
| `player/` | 재생기와 검수 도구(`check.mjs`) |
| `examples/clockkeeper/` | 견본의 원화, 설정, 재료 그림 |

## 알아둘 것

- Windows 11, Python 3.13, Node.js 24에서 확인했습니다. macOS와 Linux는 아직 시험하지 못했습니다
- 견본 그림은 이 스킬을 위해 AI로 새로 그린 창작 캐릭터입니다
- 다른 사람의 그림을 쓸 때는 권리를 먼저 확인하세요
- Live2D는 Live2D Inc.의 상표입니다. 이 프로젝트는 Live2D Inc.와 관계가 없고, Cubism 소프트웨어나 파일 형식을 쓰지 않습니다

## 라이선스

[MIT](LICENSE). 코드와 태엽지기 견본 그림 모두 해당합니다.
