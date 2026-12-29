# Contributing to Maju

For a bug report, include your app versions, macOS and Android versions, phone model and the steps that led to the problem. Say whether you used USB, Wi-Fi or the simulated console. Remove names, tokens, paths and conversation text from screenshots and logs. For security or safety concerns, follow [Security](SECURITY.md).

## Check a change

Use an Apple silicon Mac with macOS 14 or later. Keep the arm disconnected while developing. Follow [Build from source](README.md#build-from-source) for the demo and debug app. Use synthetic data for tests.

Run these commands from the repository root with uv, Node.js 22+, Python 3.10+, ShellCheck, Rust nightly, JDK 21 and Android SDK 37 installed:

```sh
python3 -m unittest discover -s .github
node --test brain/tests/*.test.mjs
shellcheck -x mac/*.sh site/*.sh phone/release.sh
bash mac/test-release.sh
cd brain
uv run --frozen pytest -q
uv run --frozen python -m maju.i18n
cd ../mac
cargo test --locked
cd ../phone
./gradlew :app:testDebugUnitTest :app:assembleDebug
```

For console copy, edit the Korean source and update `brain/maju/locales/{en,ja,zh}.json`. The optional translation tool sends strings to an AI. For the website, edit English in `site/index.html` and translations in `site/languages.js`. After editing samples or guides, run `uv run --frozen python tools/samples.py` in `brain/`, then `bash site/sync.sh` from the root. Check each language at phone and desktop widths.

To preview the Pages artifact without releases, run `echo '[]' | python3 .github/website.py _site`, then `python3 -m http.server 8080 --bind 127.0.0.1 --directory _site`. Use a fresh output directory. The Pages workflow only deploys from the public upstream repository.

## Build signed packages locally

1. Keep the Android keystore outside the checkout. Create `~/.config/maju/release.properties` with `file` set to the absolute keystore path, `alias` set to the key alias, and `password` set to the shared store and key password. Limit access to your account. Keep an offline backup of the key. Never submit it with a change.
2. Install Xcode and its command line tools. Run `./phone/release.sh` and then `./mac/package.sh` from the root. The default Mac signature is ad hoc. These commands write local artifacts to `dist/`.
3. In `dist/`, run `shasum -a 256 -c SHA256SUMS.txt`. Check the version, Android signer, third-party notices, embedded APK, bundle contents and clean installation. Test a real upgrade on a spare device before distribution. Do not distribute debug builds or local data directories.
