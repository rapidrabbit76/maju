# Maju (마주)

English · [한국어](README.ko.md) · [Install](#install) · [Parts and materials](docs/hardware.md#parts) · [Assembly](docs/hardware.md#assemble) · [Privacy](docs/privacy.md)

Maju turns an Android phone into a desk robot. The phone supplies the face, microphone and camera. An Apple silicon Mac runs the server. You choose the AI model or agent that answers. Add an SO-101 arm if you want Maju to turn and nod.

![Concept image of Maju on a desk](site/images/concept.webp)

*Concept image with the optional arm.*

- It listens for its name, talks back and shows subtitles.
- With the arm, it follows your face and learns which way to look when you return.
- Claude Code, Codex or OpenCode can use the tools and skills you allow.
- It shows which of your agents is working, waiting for you or done, and nods when a long job ends.
- It remembers what matters about you, whichever AI answers.
- Look at it and speak, and it answers without its name. Talk over it and it stops to listen.
- Ask "what's this?" to send one photo to your chosen AI. Use a model that accepts images.
- You can draw your own face for it in the console, or [make one from pictures](docs/faces.md) and share it as a zip.
- The console, the voice and the apps work in English, Korean, Japanese and Chinese.

## What you need

For conversation you need the Mac, phone, USB data cable and an AI. The [console demo](#build-from-source) runs on the Mac alone.

| You have | You get |
|---|---|
| A Mac with Apple silicon and macOS 14 or later | The local server and browser console |
| A 64-bit ARM Android phone (10 or later) and a USB data cable | The real face, voice, hearing, face tracking and agent screens |
| Optional: an SO-101 follower arm and a printed phone mount | A robot that stands up, turns and nods |

Maju also needs an AI to think with. The first run looks for Claude Code, Codex, OpenCode and Ollama on your Mac and lets you pick one. An API key for Anthropic, OpenAI, Gemini or OpenRouter works too. Windows, Linux and iPhone are not supported.

## Install

Check [Releases](https://github.com/rapidrabbit76/maju/releases) for `Maju.dmg`, `Maju.apk` and `SHA256SUMS.txt`. If these files are unavailable, [build from source](#build-from-source). The Mac app includes the APK.

1. Download all three files from the same release. In their folder, run `shasum -a 256 Maju.dmg Maju.apk` and compare both hashes with `SHA256SUMS.txt`. Stop if they differ. Matching hashes check file integrity. Only install files from a source you trust.
2. Open the DMG and drag Maju to Applications. The app uses an ad hoc signature and lacks Apple notarization. If macOS blocks it, review [Apple’s guidance](https://support.apple.com/en-us/102445) before deciding whether to proceed.
3. Open Maju and press **Set up** in the browser. Allow about 1.5 GB for Python, libraries and Android platform tools, plus space for speech models.
4. Open the [console](http://127.0.0.1:8420). Create an account before connecting services on a shared Mac. Follow the setup steps for the phone, AI and voice. You can skip the arm.

Maju stays in the menu bar. After setup it checks GitHub for updates. When you choose **Update**, it downloads and checks the new version, requests arm shutdown, replaces the app and reopens it. Watch the arm until it rests. Never rely on software alone to prevent a fall.

To remove Maju, quit it from the menu bar, then delete the app. New installations keep settings and memories in `~/Library/Application Support/Maju`. Upgrades keep using the original data folder. Back it up before deleting it.

### Connect a phone

1. On the phone, turn on **Developer options** and **USB debugging**.
2. Plug it into the Mac and accept the prompt on the phone.
3. In the console, press **Install app**, then **Pair**, and check that both screens show the same number.

If Android blocks USB installation, open `Maju.apk` in Downloads on the phone. Only authorize USB debugging for a trusted Mac. Turn off permission to install unknown apps after installation.

### Go wireless

Turn on **Go wireless** under **Devices** while the phone is connected over USB. The phone remembers this Mac and its certificate, and from then on connects over the same Wi-Fi network by itself, also after a restart. Keep the phone on a charger. If the Wi-Fi drops, the arm lies down. Installing the first app and changing permissions still need USB.

If **Devices** shows a USB connection but the phone is asleep, wake the phone and open Maju. When Android reports that the screen is off, Maju waits before launching the app automatically.

### Quiet hours

In **Name and personality**, turn on **Quiet hours for automatic speech** and choose start and end times in the Mac’s local time. The schedule is off by default. It can span midnight. Equal times disable the schedule.

During quiet hours Maju skips greetings, drowsiness reminders and spoken board updates. The board still shows tasks. Requested replies, timers, phone sound effects and face tracking stay active. Lower the arm before leaving it unattended.

### What is left

**Usage and balance** in the console shows what is left of your ElevenLabs credits, your Codex plan, OpenRouter credit, or the Claude and Codex accounts behind CLIProxy. Anthropic, OpenAI and Gemini API keys can't read their own balance, so the page links to the provider instead.

### Listening for its name

Choose **Qwen3 ASR 1.7B** (4.7 GB) for name recognition or **0.6B** (1.9 GB) for tap-to-talk. Review automatic listening separately. The phone can send speech to the Mac before it detects a name. Local recognition still sends the resulting request to your chosen AI.

## Use it with your agent

Any agent that supports MCP can use the robot.

1. Open **Agents** in the console, pick your agent and press **Create connection**.
2. Run the command or paste the settings it shows you. Each agent gets its own token, and you can disconnect them one by one.
3. Install the skill. It teaches the agent when to show something and when to speak. You can also copy [`skills/maju`](skills/maju/SKILL.md) into your skills folder.

Then ask for things like "show the test progress on the robot" or "ask me on the phone before you deploy".

| Tool | What it does |
|---|---|
| `show_screen`, `close_screen` | Shows text, numbers, lists, tables, progress, charts, images and buttons. The same `id` updates a screen in place |
| `ask_person`, `wait_press` | Asks a question and waits for a tap |
| `say`, `act` | Speaks, and makes an expression and a gesture |
| `look` | Takes one photo with the phone. You allow it with a tap each time |
| `move_head`, `set_posture`, `set_speed`, `robot_status` | Moves the arm and reports its state |

### Talk to your agent

Under **Agent for voice requests**, choose Claude Code, Codex or OpenCode. Maju starts a session with its MCP tools attached, using your existing login and tools. Leave the working folder blank to start in your home folder. You can talk to the agent without registering a project.

Follow-up requests use the same session. **Start new session** clears session approvals and opens a fresh conversation. Long-term memories stay on your Mac. Enable **Resume conversation after restart** to restore a session with the same agent within 12 hours.

Built-in chat can also delegate a task to a new OpenCode session. If you list working folders under **Tasks**, the first is the default. Otherwise Maju uses the agent folder or your home folder. Check the task and folder on your phone before approving the start.

Maju shows permission requests on the phone when the agent asks. A tool may already have permission. A working folder sets the starting directory and does not restrict access. Check the agent’s file, shell and MCP permissions before enabling voice requests. Other [Agent Client Protocol](https://agentclientprotocol.com) clients use their own settings. A tap on a screen created by an agent answers its question and does not enforce a deployment policy.

### Memory

With automatic memory on, Maju can save preferences and appointments on the Mac. Review, edit or delete notes in **Memory**. When you switch AIs, relevant notes can go to the new AI with your words. Filters can miss secrets. Keep passwords and payment details out of conversations.

### Plugins

Add a ZIP under **Plugins** or [make your own](docs/plugins.md). Python and Node.js plugins run in separate macOS sandboxes. Check their permissions, including access to conversations and the network. **Full access** plugins run inside the server and can read keys or change arm behavior. Only enable code you trust.

### Task board

The top of the phone shows what the agents on this Mac are doing, including the ones you started in a terminal. Turn it on per agent under **Task board**. For Claude Code and Codex, Maju adds hooks to their settings and keeps a backup. Codex asks you once to trust them. OpenCode needs no change. The board never calls a model.

**Usage and balance** counts reported usage for requests Maju makes. Check your provider for charges, including requests from independent agents. Cloud AI and voice services may cost money.

## Build the arm

The [parts list](docs/hardware.md#parts) covers the 12 V SO-101 follower, cables, clamps, tools, printed parts and optional riser. The arm reuses its sixth motor. You only need the follower.

For a bare Redmi Note 7, the V2 mount uses about 104 g of PLA, 4 M3×8, 8 M3×10 and 16 M3×12 button-head screws, 20 M3 nuts, EVA pads and tape. [Match the eight cap screws to the thickness of your phone](docs/hardware.md#set-the-size) before buying hardware. [Download the print plates](hardware/v2/Print/Split) and [assemble the head](docs/hardware.md#assemble).

## Safety

The arm moves by itself and can pinch or drop the phone.

- **Hold the Maju screen for two seconds to request lowering.** This requires a working connection. Keep the power switch accessible.
- Keep 30 cm around the arm clear, and leave slack in the cables.
- Cutting the 12 V power makes the arm drop at once. Support it with your hand first.
- Maju slows down at 48 °C and lies down at 55 °C. It also lies down when the phone disconnects.
- How fast it stands up and lies down are separate settings under **Body and senses**. Raise them a little at a time with your hand near the phone.
- This is a hobby project, not a certified product. Don't leave it standing unattended or near small children.

If the arm does not connect, check **Devices → Arm**. A USB board can appear even without motor power. If none of the six motors responds, check the 12 V supply and the cable from the board to motor 1. If some respond, the console lists the missing IDs. Support the arm and disconnect power before reseating cables. A reply confirms communication only.

<!--
## Space and safety

This experimental aid can miss people and obstacles. **Always keep the lowering path clear.** Manual and protective lowering continue even if monitoring reports a hazard.

Connect Android build 20 or later and open [Space and safety](http://127.0.0.1:8420/#space). Both scan modes are at the top. Select **Save map** before starting another scan if you want to keep the current results.

During a manual scan, the phone pauses face analysis and sends feature points. Check that **Received** increases. If **Features** stays at zero, aim at well-lit book spines or corners. If features appear without 3D points, keep the same object in view and move the phone slowly sideways by 5–10 cm. Outside manual scans, monitoring uses the fast face detector.

- **Manual scan**: Lower the arm and support both the arm and phone. Wait for **Motors off** before moving. Keep the phone in landscape and move slowly sideways while keeping the same features in view. Protection cannot stop hand movements. Fold the arm back down and select **Finish scan**. After an interruption the stand command stays locked until you confirm.
- **Auto scan**: Start with the arm down or standing and the phone in landscape. Clear the entire path to center and 30 cm around it. Leave cable slack and keep your face over 60 cm away. Confirm the motion. After checking the sensors and path, Maju moves to center and sweeps up to 15° each way and 7° up and down. It holds at center after scanning. Stay with the arm. Clear the path and lower it or explicitly resume tracking.

The console shows an SO-101 and V2 head model driven by measured joint angles. Drag, zoom, or switch to the top, side, or front view. Browsers without WebGL 2 show a simplified outline.

### Review the motion range

Orange boxes mark 50 mm cells containing estimated landmarks. Green dots show cells along estimated lines of sight. A ray through a cell cannot establish clearance for the whole cell. The camera can miss transparent surfaces, cables, blank surfaces, and hidden objects.

Under **Motion range**, select a height and a yaw and pitch pair to preview a pose without moving the arm. The table samples joint paths from the centered standing pose. **Blocked** indicates a joint limit, estimated obstacle, exclusion, or obstructed return. **Candidate** means nearby joint poses were observed along the path and the model found no collision. Other paths are **Unknown**. A candidate is never a guarantee of clearance.

Check each estimate against the real object. Lower the arm, select a suspected obstacle and click **Add exclusion zone**. Only registered boxes restrict rising and tracking with protection on. Unknown cells and unconfirmed estimates do not block motion. Add a larger box with a margin if needed.

### Configure monitoring and protection

1. Enable monitoring. Monitoring alone does not restrict motion. Lower the arm before disabling protection or changing exclusion zones.
2. Enter fixed exclusion boxes in millimeters. Specify each center and full dimensions relative to the base: X forward, Y left, Z up. Allow for mounting and measurement errors.
3. Optionally pair the main phone first, then connect another Android phone over USB. Authorize the rear camera on that phone. Aim the yellow rectangle at an empty approach zone outside the arm's travel and confirm the baseline. Its 8×6 grid detects changes in brightness. It does not measure depth.
4. Enable protection. Tracking slows when the estimated face distance is within 60 cm. A face within 35 cm, rapid approach, proximity, observer alerts or stale signals can pause motion. Check the area before resuming. If a zone blocks movement or the arm paused while rising, clear the path and lower it first.

The scan uses tracked image features and measured joint angles. Coverage shows where the camera pointed. Missing points do not indicate free space. Estimated points are for inspection only. Add exclusion boxes yourself. The main camera cannot reliably identify arbitrary hands or objects.

Monitoring sends no camera images to the Mac. Saving a map writes estimated landmarks, observed directions, camera positions and joint angles to `space-map.json` on the Mac. Recent face positions are transient. Clearing scan data also deletes the saved map and keeps your exclusion boxes.

-->

## Privacy

Read [what Maju stores, where it sends data and how to delete it](docs/privacy.md) before enabling the camera, microphone or agents. A saved city enables periodic Open-Meteo queries. Clear it to stop them. See [Security](SECURITY.md) before reporting sensitive issues.

With **Remember automatically**, **Face tracking** and **Where to look for people** on, Maju learns where to look after standing upright. It checks the last direction seen within five minutes, then uses frequent directions and search success rates for longer absences. **Memory** shows recent and frequent directions from the robot’s point of view. Turn off **Where to look for people** to pause learning and recall while keeping chat notes. **Reset directions** deletes only the direction record.

Angles, observation times and search statistics stay in `memory.db` on your Mac. Maju saves no images or face identifiers for this feature and never sends the direction record to the AI.

The console runs on `127.0.0.1:8420` on your Mac. Wireless mode opens a separate TLS port for the paired phone. Maju stores settings, API keys and logs on your Mac.

Your chosen AI receives the text of your requests and relevant memories. Maju can listen after you call its name, immediately after it answers, when you interrupt it or while you look at it. You can turn the last two options off. If you select ElevenLabs, speech recognition sends audio to that service and voice synthesis sends the text to read aloud.

The phone tracks faces locally and sends tracking data to the Mac. When you ask Maju to look at something, the phone gives you a second to cancel before taking a photo. The photo goes to your chosen AI. External agents need your permission for each photo.

## Build from source

| Folder | What's inside |
|---|---|
| `brain/` | The Python server and the web console |
| `phone/` | The Android app, in Kotlin |
| `mac/` | The menu bar app, in Rust with GPUI |
| `skills/` | The agent skill |
| `hardware/` | CAD, STEP and STL files |
| `site/` | The website |

Install [uv](https://docs.astral.sh/uv/). From the repository root, start a temporary console with simulated motors:

```sh
cd brain
MAJU_PORT=18420 uv run --frozen python -m maju.server --fake --no-phone
```

Open [the demo](http://127.0.0.1:18420). It skips real devices, agents and model connections. Stop with Ctrl+C to discard changes. Both flags are required for this mode.

To use a real phone without a release key, install JDK 21, Android SDK 37 and `adb`. Run `./gradlew :app:assembleDebug` in `phone/`. Quit any installed Maju server. **Disconnect the arm** and run `uv run --frozen python -m maju.server` in `brain/`. Open the [console](http://127.0.0.1:8420) and [pair the phone](#connect-a-phone). Debug and release signatures may differ. Use a spare phone to avoid losing existing app data.

See [Contributing](CONTRIBUTING.md) for tests, translations and signed builds.

## License

Code is under the [MIT license](LICENSE). The hardware design and documentation are under CC BY 4.0. [THIRD_PARTY.md](THIRD_PARTY.md) lists everything Maju builds on.
