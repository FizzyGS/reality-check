# Reality Check

<p align="center"><img src="docs/hero.png" width="100%" alt="Reality Check marking an AI-made picture in Chrome, next to the Android app"></p>

<div align="center">

![Android 11+](https://img.shields.io/badge/Android-11%2B-3DDC84) ![Chrome extension](https://img.shields.io/badge/Chrome-extension-3EA6FF) ![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB) ![MIT code](https://img.shields.io/badge/code-MIT-2ea44f) ![Models non-commercial](https://img.shields.io/badge/models-non--commercial-FFC145)

</div>

Shows what evidence there is that a **photo, video or voice was made with AI**, while you scroll, on Android and in Chrome. The checks run on your own laptop. It **never calls a video real**: without enough evidence it says "Unverified".

Built for the MBZUAI NextGen "Abu Dhabi 2056" challenge.

## What you get

<img src="docs/guide.png" width="100%" alt="You scroll, you ask why, and it listens to a call only if you say so">

<sub>Real app, test pictures.</sub>

## How it decides on TikTok

```mermaid
flowchart LR
    A["A video on screen"] --> B{"Labelled as AI?"}
    B -- yes --> C["Labelled AI"]
    B -- no --> D{"Copy of a known fake?"}
    D -- yes --> E["Known AI"]
    D -- no --> F{"Scan of 3 to 8 frames"}
    F -- strong signs --> G["Likely AI"]
    F -- not enough --> H["Unverified"]
```

## How good is it?

Measured on 254 TikTok videos on 24 December 2026, scan only, without reading labels:

| | Result |
|---|---|
| Videos from AI accounts found | 58 of 68 |
| Real videos wrongly called AI | 10 of 186, about 1 in 19 |

It misses things and is sometimes wrong. Treat it as evidence, not proof. The TikTok label reader was tested in a look-alike app on an emulator, not yet in TikTok itself. [All results and limits](docs/DETAILS.md#measured-results)

## Setup

1. Download or clone this repository.
2. Double-click `setup.bat` once. It downloads several GB of models.
3. Double-click `start-engine.bat` and leave the window open.
4. **Chrome:** open `chrome://extensions`, turn on **Developer mode**, click **Load unpacked** and choose the `extension` folder.
5. **Android:** install `Reality-Check.apk` from the [release](https://github.com/FizzyGS/reality-check/releases/latest), then follow [the phone steps](docs/DETAILS.md#start-it).

**You need:**

- Windows 10 or 11 and [Python 3.12](https://www.python.org/downloads/)
- An NVIDIA graphics card is strongly recommended. It was only tested on an RTX 4070 laptop.
- Android 11 or newer for the phone app

## Private by design

- Checks stay on your own laptop and phone. Pictures, sound and text are never saved.
- Only the apps you pick are watched.
- Calls are checked only after you start it and confirm that everyone agreed.
- Deep check, a second opinion from the outside company Sightengine, is built but switched off.

## More

<details>
<summary><b>What is in each folder</b></summary>

- `engine`: the Python program on the laptop that runs every check
- `android`: the Android app (Kotlin). With JDK 17 and the Android SDK: `gradlew assembleDebug`
- `extension`: the Chrome extension
- `bench`: training, tests and their results
- `brand`: name, colours and logo
- `demo`, `video`: the pages and scripts behind the demo and the advert

Test data, and the pictures and clips used in the demo pages, are not included because others own them.

</details>

<details>
<summary><b>What we built and what we did not</b></summary>

Ours: both apps, the engine that joins the checks, the thresholds, the tests, and the extra training of the picture and voice models. We fine-tuned open models and did not train one from zero. The starting models are Community Forensics ViT-Small, DINOv3 ViT-B/16 by Meta and voice-deepfake-guard-base. Smaug-AI-Image-Detector, tropa-mini and Silero VAD are used as they are. [Data and licences](docs/DETAILS.md#data-and-licences)

</details>

## License

Code: MIT. See [LICENSE](LICENSE).

The trained models, in the release and inside the Android app, are **not** MIT. They are for non-commercial use only, because part of the training data (OpenFake) is CC BY-NC 4.0. `picture-large.pt` is also under the [DINOv3 License](docs/DINOv3-LICENSE.md).
