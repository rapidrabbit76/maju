# Maju privacy and permissions

[한국어](privacy.ko.md) · [Setup](../README.md#install) · [Security reports](../SECURITY.md)

Maju runs a server on your Mac. Which data leaves it depends on your AI, voice services, agents and plugins. Before using it in a shared room, get permission from people who could be heard or photographed. Avoid speaking passwords or payment details. Voice recognition can mistake background speech for a request.

## What the phone sends

- **Microphone.** With permission, the phone can detect speech and send audio segments to the Mac before it recognizes a name or you tap. Automatic listening, follow-ups, interruptions, gaze and reactions to loud sounds affect when it listens. Quiet hours only limit automatic speech. To prevent recording, revoke microphone access in Android settings.
- **Camera.** Face detection runs on Android. Tracking sends measurements such as position, estimated distance and facial expressions to the Mac. The camera can be active even when no photo is requested. [Google ML Kit](https://developers.google.com/ml-kit/terms) may send diagnostic and usage metrics to Google.
- **Photos.** A visual question can trigger a photo tool. Tap during the one-second warning to cancel. The selected AI or voice agent receives the photo. A separate MCP client or a sandboxed plugin requesting a photo needs a tap each time. Disable camera access in Maju’s permissions to block the photo tool. Revoke Android camera permission to stop all camera use.
- **Sensors and screens.** The phone can report movement, proximity, light, battery and temperature. People nearby may see subtitles, task titles, memories or approval prompts. Disable subtitles and task notifications if needed.

## External connections

| Feature | Data and destination |
|---|---|
| AI and agents | Your selected endpoint or agent can receive requests, recent context, related memories, photos, tool results, robot and sensor state, task or folder names and remaining usage. A local proxy or agent may use a cloud provider. Check the destination and billing before connecting. |
| Speech | Local models run on the Mac after download. If you choose ElevenLabs, recognition sends audio and synthesis sends text. Voice and usage queries can contact ElevenLabs when a key is configured. |
| Weather | A saved city triggers periodic [Open-Meteo](https://open-meteo.com/) queries, about every ten minutes. Geocoding sends the city and language. Forecast requests send its coordinates. The AI can receive the city and weather. New installs start blank. Upgrades keep the previous value, which may have been set automatically. Clear the city under **Name and personality** to stop refreshes. Requests naming a city can still use the weather tool. |
| Setup and updates | Setup downloads Python, packages and Android tools. Speech models download separately, including from Hugging Face. After setup the Mac app checks GitHub for updates at startup and about every six hours. Servers see normal network metadata such as your IP address. |
| Other services | Configured providers or local tools may receive model, balance and usage queries. Web search can send a query to a search provider. Optional OIDC login contacts your identity provider. |

The project website stores your chosen language in browser storage. It loads the demo and samples from the site host. The demo follows your pointer without accessing your camera. GitHub Pages and linked sites have their own logging policies.

## Access to the Mac

The console listens on `127.0.0.1:8420`. Until you create a console account, other users and programs on the Mac can use it. Keep it off public networks and reverse proxies. An account protects the console. The paired phone and MCP clients use separate credentials.

USB debugging gives a trusted Mac broad control of the phone. Wireless mode opens TLS on port `8421` on all interfaces. It advertises a service including the Mac host name on the local network. The phone uses a token and certificate fingerprint supplied over USB. Disable wireless mode when unused. Never forward either port to the internet.

An agent can use your existing login, files, shell, environment, skills and MCP tools. An empty working folder starts it in your home directory. A folder does not confine it. The phone only shows approvals the agent requests. Review existing grants, especially before letting others speak to Maju. Agent tools and plugins can have their own network access. **Full access** plugins run in the server and can change safety settings. Review [plugin permissions](plugins.md#permissions) before enabling code.

## Storage and deletion

The app uses `~/Library/Application Support/Maju/`, or `~/Library/Application Support/DumDum/` for some upgrades. Source runs use `brain/data/` unless `MAJU_DATA` overrides it. Treat the entire data directory and `server.log` as private. File permissions limit access. Settings, keys and databases are not encrypted by Maju.

1. Clear the current conversation under **Chat**. This clears Maju’s replay and active conversation. Long-term notes remain. Under **Memory**, edit or delete notes, reset learned directions separately, or clear everything. Disabling learning keeps existing data. `memory.db` stores notes and direction statistics. Direction learning stores angles and times without photos or identity labels.
2. Disconnect agents and disable task-board integrations before uninstalling. Remove copied MCP settings, tokens and skills from agent configurations. Check `~/.maju/` for the hook token, script and configuration backups. The clipboard, shell history and agent session logs may contain sensitive data. Revoke exposed keys at the provider. If you use CLIProxy or ElevenLabs, also review environment and local proxy configuration.
3. Lower the arm, wait for it to rest, then quit Maju. Back up anything you want to keep. Removing the app alone leaves data behind. Delete the applicable Maju data directory to remove accounts, sessions, pairing keys, settings, API keys, memories, `usage.db`, installed faces and plugins. Remove logs separately. Speech caches and LeRobot calibration are separate and may be shared. Preserve calibration unless you intend to recalibrate.
4. On Android, clear app storage or uninstall, delete any downloaded APK and revoke USB debugging authorizations. Clear site data in the browser if needed. Review provider histories, backups and agent sessions separately. Local deletion cannot erase copies already sent elsewhere.
