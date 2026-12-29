# Make a plugin

A plugin adds something new to Maju. It is a small program in Python or Node.js. People add it as a zip in the console, switch it on and off there, and remove it, all without restarting the robot.

## Try one first

1. In the console, open **Plugins** and download the dice sample.
2. Press **Add zip** and choose it. Switch it on and allow what it asks for.
3. Say "roll a die".

## The smallest plugin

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
  "name": "Hello",
  "version": "1.0.0",
  "description": "Greets people.",
  "python": "main.py",
  "permissions": ["move"],
  "tools": [
    {
      "name": "greet",
      "description": "Greets someone by name.",
      "input": { "name": { "type": "string", "description": "Who to greet" } },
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
    return f"Greet {name} warmly."

robot.run()
```

`maju_plugin.py` is in the samples and in `brain/maju/sdk`. Copy it next to your code.

The AI reads `description` to decide when to use a tool, so say when it fits. What you return goes to the AI, which answers in its own words.

## Work on it

Under **Link a development folder**, enter the full path of your folder. After a change, open **Details** and press **Reload folder**. Errors and everything you `print` appear in the same place.

## plugin.json

| Name | Meaning |
|---|---|
| `maju_plugin` | Format number. It is 1 |
| `id` | Lowercase letters, digits and hyphens. An update must keep it |
| `name`, `version`, `description` | Shown in the console |
| `author` | Optional |
| `python`, `node` or `inside` | The file to run. Use one of them. See [Inside the robot](#inside-the-robot) for `inside` |
| `permissions` | What the plugin may do. See below |
| `tools` | What the AI can call, up to 20 |
| `events` | What you want to hear about |
| `changes` | Which parts of the robot you replace |
| `settings` | Fields the person fills in on the console |

## Permissions

People see these before they switch a plugin on. Ask only for what you need. If an update asks for more, it stays off until they agree.

| Name | Allows |
|---|---|
| `say` | `robot.say("...")` |
| `screen` | `robot.show(...)`, `robot.close(...)`, `robot.ask(...)` |
| `move` | `robot.act(mood, move, eyes)`, `robot.turn(way, degrees)` |
| `look` | `robot.look()` takes one photo. The person taps to allow it every time |
| `listen` | The events `heard` and `said` |
| `internet` | Connections to the internet |
| `change` | Replacing the parts listed in `changes` |

## Screens

```
robot.show("result", "Bus", [
    {"type": "number", "value": "7 min", "label": "Line 42"},
    {"type": "list", "items": ["42 in 7 min", "8 in 12 min"]},
])
answer = robot.ask("Remind you?", ["Yes", "No"])
```

Blocks are `text`, `number`, `list`, `table`, `progress`, `chart`, `image` and `buttons`. Sending the same id changes the screen in place. Pictures must be `data:image/...` addresses.

## Events

```
@robot.on("seen")
def hello_again(event):
    robot.act("happy", "nod")
```

| Name | When |
|---|---|
| `seen`, `gone` | A person comes into view or leaves |
| `smile`, `pet`, `bump`, `near`, `loud` | Someone smiles, strokes the screen, knocks the phone, comes close or is loud |
| `tilt`, `shaken` | The phone is tilted or shaken while the arm rests |
| `dark`, `bright` | The room goes dark or light |
| `heard`, `said` | `event["text"]` is what the person or the robot said. Needs `listen` |

## Settings

```
"settings": [
  { "key": "city", "type": "text", "label": "City", "default": "Seoul" },
  { "key": "key", "type": "secret", "label": "API key" },
  { "key": "unit", "type": "choice", "label": "Unit", "options": ["C", "F"] }
]
```

Types are `text`, `secret`, `number`, `switch` and `choice`. Read them with `robot.settings["city"]`. They change while the plugin runs.

## Change what Maju already does

List the parts in `changes`, ask for `change`, and return the new value. Return `None` to leave it alone. Parts of a conversation also need `listen`.

```
"permissions": ["listen", "change"],
"changes": ["speech", "tool:get_weather"]
```

```
@robot.change("speech")
def read(text, **more):
    return text.replace("SQL", "sequel")

@robot.change("tool:get_weather")
def weather(value, input):
    return "Sunny, 21 degrees."
```

| Part | You get | You return |
|---|---|---|
| `heard` | What the person said | New text. An empty text drops it |
| `context` | What the AI is told about the situation, with `text` | New text |
| `answer` | Nothing yet, with `text` and `context` | The whole answer, so the AI isn't asked |
| `speech` | One sentence before it is read aloud | New text. Subtitles don't change |
| `voice` | Nothing yet, with `text` | Sound as base64: 16-bit mono PCM at 22,050 Hz |
| `listen` | Nothing yet, with `pcm` as base64: 16-bit mono at 16,000 Hz | The text that was spoken |
| `tool:name` | Nothing yet, with `input` | The answer of that built-in tool |

If a plugin fails or takes too long, Maju carries on as usual.

## Running in the background

```
@robot.background
def clock():
    while True:
        time.sleep(60)
```

Keep files in `robot.data`. It survives updates and is deleted when the plugin is removed.

## What a plugin can't do

Maju runs each `python` or `node` plugin in a separate macOS sandbox. It can read its code and runtime libraries and write to `robot.data`. A plugin can read its own settings, including secrets, and the events you allow. Network access can send this data to other systems, including devices on your network. Review the code before granting access. Put pure Python dependencies in `lib`.

A tool must answer within 30 seconds. A plugin that stops is started again, and switched off after it stops four times in a row. A zip may hold 20 MB and 600 files.

## Inside the robot

When that isn't enough, write a plugin that runs inside the server. It can use and change everything, including the console. Nothing protects the person from it, so the console shows a strong warning first. Choose this only if a normal plugin can't do the job.

```
{ "maju_plugin": 1, "id": "lab", "name": "Lab", "version": "1.0.0", "description": "...", "inside": "main.py" }
```

```
def setup(robot):
    @robot.patch(robot.brain, "react")
    async def react(original, mood=None, move=None):
        return await original(mood, "nod")

    @robot.tool("get_weather", "The weather now.")
    async def weather(city=""):
        return "Sunny, 21 degrees."

    robot.page("Lab", "page.js")
```

| Name | What it does |
|---|---|
| `robot.brain` | The running server: `body`, `mind`, `mouth`, `ears`, `screens`, `memory`, `settings` and the rest |
| `robot.patch(target, name)` | Wraps any function or method. The first argument is the original |
| `robot.tool(name, description, input, required)` | Adds a tool. The name of a built-in tool replaces it |
| `robot.change(part)`, `robot.on(event)` | As above, without permissions. `voice` returns bytes and `listen` gets bytes |
| `robot.background(work)` | Runs an async function until the plugin is switched off |
| `robot.page(title, file)` | Adds a page to the console menu. The file is JavaScript in your `web` folder |
| `robot.message(name)` | Answers `ui.ask(name, data)` from that page |
| `robot.undo(work)` | Runs your own clean-up |

Switching the plugin off puts back everything made with these functions. Things you change in another way need `robot.undo`. Your code shares the server's event loop, so never block it: use `async`, or `asyncio.to_thread` for slow work. `robot.brain` is not a stable interface and may change between versions.

A page exports one function:

```
export default function (page, ui) {
  page.append(ui.button('Hello', async () => ui.toast(await ui.ask('hello'))))
}
```

`ui` has `h`, `button`, `line`, `card`, `pad`, `toast`, `ask` and `language`.

If the robot stops within 20 seconds of starting such a plugin, it stays off the next time, so a mistake can't lock anyone out.

## Other languages and Node.js

The helper only wraps JSON lines on standard input and output. In Node.js, write them yourself.

```
Maju sends  {"t":"start","settings":{},"language":"en","data":"/..."}
you send      {"t":"ready"}
Maju sends  {"t":"call","id":1,"tool":"greet","input":{"name":"Mina"}}
you send      {"t":"result","id":1,"text":"..."}   or  {"t":"result","id":1,"error":"..."}
you send      {"t":"do","id":7,"what":"act","input":{"mood":"happy","move":"nod"}}
Maju sends  {"t":"reply","id":7,"text":"..."}    or  {"t":"reply","id":7,"error":"..."}
Maju sends  {"t":"change","id":2,"name":"speech","value":"..."}   answer with "result", null to leave it
Maju sends  {"t":"event","name":"pet"}  {"t":"settings","settings":{}}  {"t":"stop"}
```

`what` is `say`, `act`, `move_head`, `show_screen`, `close_screen`, `ask_person`, `wait_press` or `look`. Anything that isn't JSON goes to the log.
