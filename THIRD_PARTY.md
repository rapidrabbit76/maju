# Licenses

Maju's software, including its hardware scripts, is under the [MIT license](LICENSE). The head design (`hardware/`: CAD, STL, STEP and pictures) and the documentation are under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). When sharing the design or documentation, credit [Maju](https://github.com/rapidrabbit76/maju) and the [author named in LICENSE](LICENSE), link to the source and license, and indicate changes. Third-party materials retain their own licenses.

## Files included in the repository

- **SO-101 visualization.** `brain/maju/web/maju.mesh` incorporates arm and servo meshes from [TheRobotStudio/SO-ARM100, revision 141aea7](https://github.com/TheRobotStudio/SO-ARM100/tree/141aea7bcac2744d92998e30268c413202a56f96/Simulation/SO101), under [Apache-2.0](brain/maju/web/SO101-LICENSE.txt). `brain/tools/arm_mesh.py` reads `so101_new_calib.urdf`, scales and reorients the visuals, simplifies and colors the meshes, and replaces the gripper with the Maju V2 head and a phone model. Keep this modification notice and the Apache license with the mesh. The hardware checks download reference meshes from the same revision. The stock follower print files are available [upstream](https://github.com/TheRobotStudio/SO-ARM100/tree/141aea7bcac2744d92998e30268c413202a56f96/STL/SO101).
- **Boltty.** The console styling in `brain/maju/web/boltty.css` draws on [Boltty](https://github.com/rapidrabbit76/Boltty). See the [upstream MIT license](https://github.com/rapidrabbit76/Boltty/blob/f00f074a61cdfbe53011d1f2ebdf5513e24fe161/LICENSE) and the notice below.
- **Gradle Wrapper.** `phone/gradlew`, `phone/gradlew.bat` and `phone/gradle/wrapper/gradle-wrapper.jar` are build tools under [Apache-2.0](https://github.com/gradle/gradle/blob/v9.9.4/LICENSE). The JAR contains `META-INF/LICENSE`. The wrapper downloads Gradle 9.9.4.

## Mac and Android distributions

`mac/package.sh` includes the Mac executable, the Android APK, uv, the Python source and lockfile, web assets, skills, `LICENSE` and this file. The [Apache 2.0 license text](brain/maju/web/SO101-LICENSE.txt) accompanies the web assets. `Contents/Resources/Rust-notices.txt` lists resolved macOS crates and collects license files supplied at their package roots. The APK includes `assets/licenses/` with the dependency list, this file and available archive notices, including the ML Kit license indexes and texts. Review dependencies without bundled notices before each binary release.

| Component | License and source |
|---|---|
| [GPUI](https://crates.io/crates/gpui/0.3.0) and [gpui_platform](https://crates.io/crates/gpui_platform/0.3.0) | Apache-2.0. Copyright 2022 - 2025 Zed Industries, Inc. |
| [anyhow](https://crates.io/crates/anyhow), [async-channel](https://crates.io/crates/async-channel), [libc](https://crates.io/crates/libc), [serde_json](https://crates.io/crates/serde_json), [tempfile](https://crates.io/crates/tempfile) | MIT or Apache-2.0 |
| [objc2](https://crates.io/crates/objc2/0.6.5), [objc2-foundation](https://crates.io/crates/objc2-foundation/0.3.2) | [MIT](https://github.com/madsmtm/objc2/blob/d7d2fa23ceaa5e6096c923b081040e5d81b3b9df/LICENSE.md) |
| [objc2-app-kit 0.3.2](https://crates.io/crates/objc2-app-kit/0.3.2) | Zlib, Apache-2.0 or MIT |
| [uv 0.14.0](https://github.com/astral-sh/uv/tree/0.14.0) | [MIT](https://github.com/astral-sh/uv/blob/0.14.0/LICENSE-MIT) or [Apache-2.0](https://github.com/astral-sh/uv/blob/0.14.0/LICENSE-APACHE) |
| [AndroidX Activity](https://developer.android.com/jetpack/androidx/releases/activity), [CameraX](https://developer.android.com/jetpack/androidx/releases/camera), [OkHttp 5.5.1](https://github.com/square/okhttp/tree/parent-5.5.1) | Apache-2.0 |
| [ML Kit face detection 16.1.7](https://developers.google.com/ml-kit/vision/face-detection/android) | [Google ML Kit terms](https://developers.google.com/ml-kit/terms). The [Android library archive](https://dl.google.com/dl/android/maven2/com/google/mlkit/face-detection/16.1.7/face-detection-16.1.7.aar) contains `third_party_licenses.txt` and its index, `third_party_licenses.json`. See Google's [open-source notices guide](https://developers.google.com/android/guides/opensource). |

Source for components under the [Mozilla Public License 2.0](https://mozilla.org/MPL/2.0/):

- The Mac dependency graph includes `option-ext` 0.2.0. Download its [source archive](https://static.crates.io/crates/option-ext/option-ext-0.2.0.crate), including `LICENSE.txt`.
- OkHttp supplies `assets/PublicSuffixDatabase.list` in the APK. See the [Public Suffix List](https://publicsuffix.org/list/), [source snapshot for OkHttp 5.5.1](https://github.com/square/okhttp/blob/parent-5.5.1/okhttp/src/jvmTest/resources/okhttp3/internal/publicsuffix/public_suffix_list.dat) and [upstream notice](https://github.com/square/okhttp/blob/parent-5.5.1/okhttp/src/jvmTest/resources/okhttp3/internal/publicsuffix/NOTICE).

## Downloads after installation

The Mac app downloads [Android SDK Platform-Tools](https://developer.android.com/tools/releases/platform-tools) from Google for phone connections. The [Android SDK terms](https://developer.android.com/studio/terms) apply. uv installs the Python packages specified in `brain/pyproject.toml` and `brain/uv.lock`.

| Python packages | License |
|---|---|
| [LeRobot with Feetech support](https://pypi.org/project/lerobot/0.7.1/), [rustypot](https://pypi.org/project/rustypot/1.16.0/) | Apache-2.0 |
| [pySerial](https://github.com/pyserial/pyserial/blob/v3.5/LICENSE.txt) | BSD-3-Clause |
| [aiohttp](https://pypi.org/project/aiohttp/3.14.5/) | Apache-2.0 and MIT |
| [NumPy](https://pypi.org/project/numpy/2.5.5/) | BSD-3-Clause, 0BSD, MIT, Zlib and CC0-1.0. See the installed distribution's license files. |
| [Pillow](https://pypi.org/project/pillow/13.0.0/) | MIT-CMU |
| [mlx-qwen3-asr](https://pypi.org/project/mlx-qwen3-asr/0.4.4/), [huggingface-hub](https://pypi.org/project/huggingface-hub/2.8.0/) | Apache-2.0 |
| [MLX](https://pypi.org/project/mlx/0.33.0/), [mlx-audio](https://pypi.org/project/mlx-audio/0.6.13/), [Supertonic Python SDK](https://pypi.org/project/supertonic/1.3.1/) | MIT |

The speech model weights download separately. The Supertonic SDK and model have different licenses.

| Model weights | License |
|---|---|
| Qwen3-ASR [0.6B](https://huggingface.co/Qwen/Qwen3-ASR-0.6B) and [1.7B](https://huggingface.co/Qwen/Qwen3-ASR-1.7B), [Qwen3-TTS 0.6B CustomVoice 8-bit](https://huggingface.co/mlx-community/Qwen3-TTS-12Hz-0.6B-CustomVoice-8bit) | Apache-2.0 |
| [Supertonic 3](https://huggingface.co/Supertone/supertonic-3) | [BigScience Open RAIL-M](https://huggingface.co/Supertone/supertonic-3/blob/main/LICENSE), including restrictions on use |

## MIT notices

Boltty:

```text
MIT License

Copyright (c) 2026 Enko
```

uv 0.14.0:

```text
MIT License

Copyright (c) 2025-2026 Astral Software Inc.
Copyright (c) 2026 OpenAI
```

Taffy 0.16.1 ([license](https://github.com/DioxusLabs/taffy/blob/d0ab9cf7344d702d2d24774d31e5237bde989c14/LICENSE)):

```text
Copyright (c) 2018 Visly Inc.
Copyright (c) 2026 Taffy Authors
```

The following permission and warranty notice applies to the copyright notices above. The [`objc2` family](https://github.com/madsmtm/objc2/blob/d7d2fa23ceaa5e6096c923b081040e5d81b3b9df/LICENSE.md) (including work by Steven Sheldon and Mads Marquart) and [SeaHash](https://crates.io/crates/seahash/4.1.0) (ticki and Tom Almeida) also use the MIT license.

```text
Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## Unicode notices

The Mac dependency graph includes [ICU4X](https://github.com/unicode-org/icu4x) crates and [unicode-ident](https://github.com/dtolnay/unicode-ident). The following permission notice applies to the respective Unicode materials in those crates.

```text
UNICODE LICENSE V3

COPYRIGHT AND PERMISSION NOTICE

Copyright © 2020-2024 Unicode, Inc.
Copyright © 1991-2023 Unicode, Inc.

NOTICE TO USER: Carefully read the following legal agreement. BY
DOWNLOADING, INSTALLING, COPYING OR OTHERWISE USING DATA FILES, AND/OR
SOFTWARE, YOU UNEQUIVOCALLY ACCEPT, AND AGREE TO BE BOUND BY, ALL OF THE
TERMS AND CONDITIONS OF THIS AGREEMENT. IF YOU DO NOT AGREE, DO NOT
DOWNLOAD, INSTALL, COPY, DISTRIBUTE OR USE THE DATA FILES OR SOFTWARE.

Permission is hereby granted, free of charge, to any person obtaining a
copy of data files and any associated documentation (the "Data Files") or
software and any associated documentation (the "Software") to deal in the
Data Files or Software without restriction, including without limitation
the rights to use, copy, modify, merge, publish, distribute, and/or sell
copies of the Data Files or Software, and to permit persons to whom the
Data Files or Software are furnished to do so, provided that either (a)
this copyright and permission notice appear with all copies of the Data
Files or Software, or (b) this copyright and permission notice appear in
associated Documentation.

THE DATA FILES AND SOFTWARE ARE PROVIDED "AS IS", WITHOUT WARRANTY OF ANY
KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF
MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT OF
THIRD PARTY RIGHTS.

IN NO EVENT SHALL THE COPYRIGHT HOLDER OR HOLDERS INCLUDED IN THIS NOTICE
BE LIABLE FOR ANY CLAIM, OR ANY SPECIAL INDIRECT OR CONSEQUENTIAL DAMAGES,
OR ANY DAMAGES WHATSOEVER RESULTING FROM LOSS OF USE, DATA OR PROFITS,
WHETHER IN AN ACTION OF CONTRACT, NEGLIGENCE OR OTHER TORTIOUS ACTION,
ARISING OUT OF OR IN CONNECTION WITH THE USE OR PERFORMANCE OF THE DATA
FILES OR SOFTWARE.

Except as contained in this notice, the name of a copyright holder shall
not be used in advertising or otherwise to promote the sale, use or other
dealings in these Data Files or Software without prior written
authorization of the copyright holder.
```

Portions of ICU4X may have been adapted from ICU4C and/or ICU4J.
ICU 1.8.1 to ICU 57.1 © 1995-2016 International Business Machines Corporation and others.
