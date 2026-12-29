# 플러그인 만들기

플러그인은 마주에 새 기능을 더하는 작은 프로그램입니다. Python이나 Node.js로 만듭니다. 쓰는 사람은 콘솔에서 zip으로 넣고, 켜고 끄고, 뺍니다. 로봇을 다시 켜지 않아도 됩니다.

## 먼저 하나 써 보기

1. 콘솔의 **플러그인**에서 주사위 견본을 받습니다.
2. **zip 넣기**로 넣고, 스위치를 켜서 권한을 허락합니다.
3. "주사위 굴려 줘"라고 말합니다.

## 가장 작은 플러그인

```
hello/
  plugin.json
  main.py
  maju_plugin.py
```

```
{
  "maju_plugin": 1,
  "id": "hello",
  "name": "인사",
  "version": "1.0.0",
  "description": "이름을 부르며 인사합니다.",
  "python": "main.py",
  "permissions": ["move"],
  "tools": [
    {
      "name": "greet",
      "description": "누군가에게 이름을 부르며 인사할 때 쓴다.",
      "input": { "name": { "type": "string", "description": "인사할 사람" } },
      "required": ["name"]
    }
  ]
}
```

```
from maju_plugin import Plugin

robot = Plugin()

@robot.tool
def greet(name):
    robot.act("happy", "nod")
    return f"{name}에게 반갑게 인사해라."

robot.run()
```

`maju_plugin.py`는 견본 zip과 `brain/maju/sdk`에 있습니다. 내 코드 옆에 복사합니다.

AI는 `description`을 읽고 언제 쓸지 정합니다. 그러니 어떤 때 쓰는지를 적습니다. 돌려준 글은 AI에게 가고, AI가 자기 말로 바꿔 대답합니다.

## 고치면서 시험하기

**개발하는 폴더 연결하기**에 폴더의 전체 경로를 적습니다. 코드를 고친 다음 **자세히 → 폴더 다시 읽기**를 누릅니다. 오류와 `print`로 찍은 글도 같은 곳에 나옵니다.

## plugin.json

| 이름 | 뜻 |
|---|---|
| `maju_plugin` | 규격 번호. 지금은 1 |
| `id` | 영어 소문자, 숫자, 줄표. 새 버전에서도 같아야 합니다 |
| `name`, `version`, `description` | 콘솔에 보이는 이름, 버전, 설명 |
| `author` | 만든 사람. 없어도 됩니다 |
| `python`, `node`, `inside` | 실행할 파일. 하나만 적습니다. `inside`는 아래 "로봇 안에서 돌리기"를 봅니다 |
| `permissions` | 필요한 권한 |
| `tools` | AI가 부를 수 있는 기능. 20개까지 |
| `events` | 받고 싶은 소식 |
| `changes` | 바꾸려는 원래 기능 |
| `settings` | 쓰는 사람이 콘솔에서 채우는 값 |

## 권한

쓰는 사람은 켜기 전에 이 목록을 봅니다. 꼭 필요한 것만 적습니다. 새 버전이 권한을 더 바라면 다시 허락할 때까지 꺼져 있습니다.

| 이름 | 할 수 있는 일 |
|---|---|
| `say` | `robot.say("...")` |
| `screen` | `robot.show(...)`, `robot.close(...)`, `robot.ask(...)` |
| `move` | `robot.act(표정, 몸짓, 눈)`, `robot.turn(방향, 각도)` |
| `look` | `robot.look()`으로 사진 한 장. 찍을 때마다 폰에서 허락을 받습니다 |
| `listen` | `heard`, `said` 소식 받기 |
| `internet` | 인터넷 연결 |
| `change` | `changes`에 적은 원래 기능 바꾸기 |

## 화면 띄우기

```
robot.show("result", "버스", [
    {"type": "number", "value": "7분", "label": "42번"},
    {"type": "list", "items": ["42번 7분 뒤", "8번 12분 뒤"]},
])
answer = robot.ask("알려 줄까요?", ["네", "아니요"])
```

블록은 `text`, `number`, `list`, `table`, `progress`, `chart`, `image`, `buttons`입니다. 같은 id로 다시 보내면 그 자리에서 바뀝니다. 그림은 `data:image/...` 주소만 됩니다.

## 소식 받기

```
@robot.on("seen")
def hello_again(event):
    robot.act("happy", "nod")
```

| 이름 | 언제 |
|---|---|
| `seen`, `gone` | 사람이 보이기 시작하거나 사라졌을 때 |
| `smile`, `pet`, `bump`, `near`, `loud` | 웃을 때, 쓰다듬을 때, 부딪혔을 때, 가까이 왔을 때, 큰 소리가 날 때 |
| `tilt`, `shaken` | 팔이 누워 있을 때 폰을 기울이거나 흔들면 |
| `dark`, `bright` | 방이 어두워지거나 밝아졌을 때 |
| `heard`, `said` | `event["text"]`에 사람이나 로봇이 한 말. `listen` 권한이 필요합니다 |

## 설정

```
"settings": [
  { "key": "city", "type": "text", "label": "도시", "default": "서울" },
  { "key": "key", "type": "secret", "label": "API 키" },
  { "key": "unit", "type": "choice", "label": "단위", "options": ["C", "F"] }
]
```

종류는 `text`, `secret`, `number`, `switch`, `choice`입니다. `robot.settings["city"]`로 읽고, 켜져 있는 동안에도 바뀝니다.

## 원래 있던 기능 바꾸기

바꿀 자리를 `changes`에 적고 `change` 권한을 넣은 다음, 새 값을 돌려줍니다. `None`을 돌려주면 그대로 둡니다. 대화에 관한 자리는 `listen` 권한도 필요합니다.

```
"permissions": ["listen", "change"],
"changes": ["speech", "tool:get_weather"]
```

```
@robot.change("speech")
def read(text, **more):
    return text.replace("SQL", "시퀄")

@robot.change("tool:get_weather")
def weather(value, input):
    return "맑음, 21도"
```

| 자리 | 받는 것 | 돌려주는 것 |
|---|---|---|
| `heard` | 사람이 한 말 | 새 글. 빈 글이면 못 들은 것으로 합니다 |
| `context` | AI에게 알려주는 상황, 그리고 `text` | 새 글 |
| `answer` | 비어 있음, 그리고 `text`와 `context` | 대답 전체. AI에게 묻지 않습니다 |
| `speech` | 소리 내어 읽기 직전의 한 문장 | 새 글. 자막은 바뀌지 않습니다 |
| `voice` | 비어 있음, 그리고 `text` | 소리. 22,050Hz 16비트 한 채널 PCM을 base64로 |
| `listen` | 비어 있음, 그리고 `pcm`(16,000Hz 16비트 한 채널, base64) | 받아쓴 글 |
| `tool:이름` | 비어 있음, 그리고 `input` | 그 도구의 답 |

플러그인이 실패하거나 너무 오래 걸리면 마주는 원래대로 합니다.

## 뒤에서 계속 돌리기

```
@robot.background
def clock():
    while True:
        time.sleep(60)
```

파일은 `robot.data` 폴더에 둡니다. 새 버전으로 바꿔도 남고, 플러그인을 빼면 지워집니다.

## 할 수 없는 일

마주는 `python`과 `node` 플러그인을 각각 별도의 macOS 샌드박스에서 실행합니다. 플러그인은 자기 코드와 실행에 필요한 라이브러리를 읽고 `robot.data`에 파일을 씁니다. 직접 입력한 비밀값을 포함한 자체 설정과 허용한 이벤트도 읽습니다. 네트워크를 허용하면 같은 네트워크의 기기나 외부 서버에 이 정보를 보낼 수 있습니다. 권한을 주기 전에 코드를 확인하세요. 순수 Python 패키지는 `lib` 폴더에 넣습니다.

기능은 30초 안에 답해야 합니다. 꺼지면 다시 켜고, 연달아 네 번 꺼지면 멈춥니다. zip은 20MB, 파일 600개까지입니다.

## 로봇 안에서 돌리기

위의 방법으로 모자라면 서버 안에서 도는 플러그인을 만듭니다. 콘솔까지 포함해 무엇이든 쓰고 바꿀 수 있습니다. 쓰는 사람을 지켜 주는 장치가 없어서 콘솔이 켜기 전에 크게 경고합니다. 보통 플러그인으로 안 될 때만 고릅니다.

```
{ "maju_plugin": 1, "id": "lab", "name": "실험실", "version": "1.0.0", "description": "...", "inside": "main.py" }
```

```
def setup(robot):
    @robot.patch(robot.brain, "react")
    async def react(original, mood=None, move=None):
        return await original(mood, "nod")

    @robot.tool("get_weather", "지금 날씨")
    async def weather(city=""):
        return "맑음, 21도"

    robot.page("실험실", "page.js")
```

| 이름 | 하는 일 |
|---|---|
| `robot.brain` | 돌고 있는 서버. `body`, `mind`, `mouth`, `ears`, `screens`, `memory`, `settings` 등 |
| `robot.patch(대상, 이름)` | 어떤 함수든 감쌉니다. 첫 값으로 원래 함수가 들어옵니다 |
| `robot.tool(이름, 설명, input, required)` | 도구를 더합니다. 원래 있던 이름이면 그것을 대신합니다 |
| `robot.change(자리)`, `robot.on(소식)` | 위와 같고 권한이 필요 없습니다. `voice`는 bytes를 돌려주고 `listen`은 bytes를 받습니다 |
| `robot.background(함수)` | 꺼질 때까지 도는 async 함수 |
| `robot.page(제목, 파일)` | 콘솔 메뉴에 화면을 더합니다. 파일은 `web` 폴더의 JavaScript입니다 |
| `robot.message(이름)` | 그 화면이 `ui.ask(이름, 값)`으로 물으면 답합니다 |
| `robot.undo(함수)` | 뺄 때 할 뒷정리 |

끄면 위의 함수로 한 일은 모두 원래대로 돌아옵니다. 다른 방법으로 바꾼 것은 `robot.undo`로 되돌립니다. 서버와 같은 흐름에서 돌기 때문에 멈춰 세우면 로봇도 멈춥니다. `async`를 쓰고, 오래 걸리는 일은 `asyncio.to_thread`로 넘깁니다. `robot.brain`의 속은 버전에 따라 바뀔 수 있습니다.

화면 파일은 함수 하나를 내보냅니다.

```
export default function (page, ui) {
  page.append(ui.button('안녕', async () => ui.toast(await ui.ask('hello'))))
}
```

`ui`에는 `h`, `button`, `line`, `card`, `pad`, `toast`, `ask`, `language`가 있습니다.

이런 플러그인을 켠 지 20초 안에 로봇이 꺼지면, 다음에 켤 때 그 플러그인은 꺼 둡니다.

## Node.js로 만들기

도우미는 표준 입출력으로 JSON을 한 줄씩 주고받을 뿐입니다. Node.js에서는 직접 주고받습니다.

```
마주  {"t":"start","settings":{},"language":"ko","data":"/..."}
나      {"t":"ready"}
마주  {"t":"call","id":1,"tool":"greet","input":{"name":"미나"}}
나      {"t":"result","id":1,"text":"..."}   또는  {"t":"result","id":1,"error":"..."}
나      {"t":"do","id":7,"what":"act","input":{"mood":"happy","move":"nod"}}
마주  {"t":"reply","id":7,"text":"..."}    또는  {"t":"reply","id":7,"error":"..."}
마주  {"t":"change","id":2,"name":"speech","value":"..."}   result로 답하고, 그대로 두려면 null
마주  {"t":"event","name":"pet"}  {"t":"settings","settings":{}}  {"t":"stop"}
```

`what`은 `say`, `act`, `move_head`, `show_screen`, `close_screen`, `ask_person`, `wait_press`, `look`입니다. JSON이 아닌 줄은 기록에 남습니다.
