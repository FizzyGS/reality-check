# Reality Check 0.4: all the details

Shows what evidence there is that a video, photo or voice was made with AI, while you scroll, on an Android phone and in Chrome on a PC.
It can also check a call for an AI voice and check text, but only when you ask.

**It never calls a video real.** Apps like TikTok squeeze videos until the traces of AI are gone, so "we found nothing" is not "it is real". In TikTok
the strongest evidence decides, in this order:
1. **Declared:** TikTok's own AI label is on the video ("Labelled AI"), or the creator's hashtags say so (a softer "Creator's tags say AI").
2. **Known:** it is a copy of a fake that fact-checkers exposed.
3. **Scanned:** our larger model looks at three to eight frames on the laptop ("Likely AI"). It answers alone here, because on real TikTok videos the
   vote of all three called too many real ones AI.
4. **Deep check:** only after a tap, up to three pictures go to an outside detector, Sightengine. Built, but switched off: it has not passed its test yet.
   The button appears once the keys are in `engine/keys.env` and `TESTED` in `engine/deep.py` is True.
5. **Nothing found:** "Unverified".

A tap on the pill in TikTok opens a card with one line for each of these.
The numbers for real TikTok videos are under "Measured results".
Built for the MBZUAI NextGen "Abu Dhabi 2056" challenge. Short version and setup: [README](../README.md).

## Start it
1. Double-click `start-engine.bat` and leave the window open.
2. **PC:** in Chrome open `chrome://extensions`, turn on Developer mode, choose "Load unpacked", pick the `extension` folder.
3. **Android, without a cable:** run `start-engine.bat --lan` and `engine\.venv\Scripts\python.exe tools\serve_app.py`. Open the address of the second one in the
   phone's browser, install the app, and turn on the radar in Accessibility settings. In the app choose Laptop, then "Connect without a cable", and type the
   address and pairing code from the engine window. The code stays the same (`engine/pairing.txt`). If the Wi-Fi keeps devices apart, turn on Windows
   Mobile hotspot, let the phone join it and use `192.168.137.1:8756`.
   **With a cable:** turn on USB debugging, install the app, and run `start-engine.bat` after plugging the phone in.
   When the laptop is not reached, the pill says "Laptop not connected" or "Wrong pairing code". Only TikTok is watched until you pick other apps.
4. **Voices in videos (Android):** tap the "Voices" tile and accept Android's question about sharing the screen. Android asks
   every time. This uses only the sound other apps play, never the microphone.
5. **Text:** select at least 120 words. On the PC click "Check this text". On Android pick "Reality Check" in the menu that
   appears over the selection.
6. **Calls:** on Android tap the "Calls" tile, on the PC click the extension's button on the tab with the call. See the rules below.

## Change the brand
Edit `brand/brand.json` (name, slogan, colours), save the logo as `brand/logo.png` (transparent), then run
`engine\.venv\Scripts\python.exe brand\apply.py` and rebuild the phone app with `build-android.ps1`.
The logo was drawn with Google Gemini, based on the pill the tool shows on screen. `brand/cut_logo.py` cuts it out of its background.

## How it works
1. **File check** (`engine/credentials.py`): reads C2PA Content Credentials and AI labels inside the original file.
   Works on PC only. A phone screen shows pixels, not the file.
2. **Pixel scan** (`engine/detectors.py`): three models vote, each counting the same. One is Smaug-AI-Image-Detector by
   Abacus.AI (Apache 2.0). The other two are fine-tuned by us (`engine/our_scan.py`, `bench/train_mixed.py`): a small one and a larger one. They look
   at three places in the picture and also score small squares, which is how "Mixed" (part real, part AI) is found. For videos, in the app's TikTok reader
   and in Chrome, only the larger one answers, on up to eight frames, about 0.13 seconds each (`score_video`).
   **Known AI images** (`engine/known.py`): 13 famous fakes that fact-checkers exposed are recognised by their shapes, even cropped or stamped.
   It only knows the fakes on that list (`bench/make_known.py`). Laptop only.
3. **Phone backup** (`android/.../PhoneModel.kt`): our small model alone, shrunk to 24 MB, runs on the phone without the laptop.
4. **Labels and hashtags** (`android/.../Declared.kt`): reads TikTok's visible text. Comments are ignored, and the text is not stored.
5. **Deep check** (`engine/deep.py`): asks Sightengine through the laptop. The two keys are in `engine/keys.env` on the laptop, never in the app.
6. **Voice scan** (`engine/voice.py`): a speech finder (Silero VAD, MIT) picks out the talking, then
   our fine-tuned voice model judges it. It starts from voice-deepfake-guard-base (Apache 2.0). We trained it further
   on 1,029 clips so it also works on call sound and on a voice coming out of a loudspeaker (`bench/train_voice.py`).
7. **Text check** (`engine/text.py`): tropa-mini (Apache 2.0).

Checks stay on your own laptop and phone unless you tap Deep check, which sends up to three pictures of that video to Sightengine, an outside company.
The app asks before the first time. Everything else also works without internet. We never save pictures, sound or text.

## What we built ourselves, and what we did not
- Ours: both apps, the engine that joins the checks, the way video frames and votes are combined, every threshold, the tests, and the
  extra training of the image model and the voice model.
- Not ours: the starting models named in this file. Our image model is Community Forensics ViT-Small (MIT), trained further
  ("fine-tuned") on about 83,000 pictures and video frames. The larger one starts from DINOv3 ViT-B/16 by Meta. We did not train a model from zero.

## Calls and privacy
- Off until you start it, for one call. You must first tick that everyone it can hear has agreed.
- The pill shows it on top of every app for as long as it listens, with a button to stop.
- Sound is held in memory for six seconds, checked on your own laptop, then overwritten. There is no recording and no file.
- **Law:** in the UAE, Article 44 of Federal Decree-Law 34 of 2021 is reported to forbid recording or listening in on conversations
  without consent, with fines of AED 150,000 to 500,000 and prison
  ([law firm summary](https://www.legal500.com/firms/18180-awatif-mohammad-shoqi-advocates-legal-consultancy/c-united-arab-emirates/news-and-developments/framework-of-cybercrime-and-online-defamation-laws-in-the-united-arab-emirates),
  [official text](https://uaelegislation.gov.ae/en/legislations/1526/download)). We are not lawyers: get advice before real use.
- **Android:** an app may only hear a call through the microphone, with the speaker on, and only as an accessibility service
  ([Android documentation](https://developer.android.com/media/platform/sharing-audio-input)). Google Play does not allow
  accessibility services for remote call recording ([9to5Google, 2022](https://9to5google.com/2022/04/21/google-will-block-all-third-party-call-recording-apps-on-play-store-from-may-11/)),
  so this feature is a demonstration, not something we could simply put in the store.
- **PC:** the extension hears only the tab with the call, so the other side and not your own microphone.
- Over a hotspot, sound travels to the laptop protected only by the hotspot's password. Prefer the cable for calls.

## Measured results
Every number comes from a script in `bench/` and is stored in `bench/results_*.json` or `bench/scores_*.npz`.

**Real TikTok videos, 24 December 2026** (`bench/tiktok_real.py`). Videos downloaded from TikTok at 540p and shown to the engine as a phone would. "Called AI" means
the red tag appeared at any moment from the third frame on. The first round was used to choose the model and the limit. The second round has other news and
older accounts, and other videos from the same AI accounts. It was not used to choose anything.

| Laptop, scan only, without labels or hashtags | First round | Second round |
|---|---|---|
| **AI** accounts (Bigfoot vlogs, Kling, Hailuo and others) | 33 of 40 | 25 of 28 |
| **Real:** news, sport and nature | 4 of 31 wrongly called AI | 4 of 41 |
| **Real:** posted before 2023 | 0 of 63 wrongly called AI | 2 of 51 |

- Together: 58 of 68 AI videos found, 10 of 186 real ones wrongly called AI, about 1 in 19. Studio news, space footage and slow-motion wildlife are the weak spot.
- The first round by the same rule, on the 134 videos every version scored: the ready-made Smaug model alone found 27 of 40 AI videos and wrongly flagged
  14 of 94 real ones. The old vote of three found 38 of 40 but wrongly flagged 35 of 94. The new scan found 33 of 40 and wrongly flagged 4 of 94.
- Chrome uses the same video scan since 25 December. In a test page with 16 of these videos it tagged 6 of 8 AI ones and none of 8 real ones.
- The AI accounts post AI videos, but we did not check every single one by hand. "Before 2023" is our sign for real: good AI video did not exist yet.
- Phone alone, without the laptop: 19 of 72 AI videos found, 2 of 187 real ones wrongly called AI. Its limit was chosen on these same videos.
- The labels were tested in a look-alike of TikTok on an emulator, not yet in the TikTok app itself.

**Pictures, version of 24 December 2026.** Trained again with thumbnails, posters, edited photos and joined real + AI pictures. The edges were chosen on
other pictures than these (`bench/fit_new.py`, `bench/live_test.py`). We did compare a few settings on these tables before choosing, so expect slightly less in real life.

| Laptop, pictures collected from the internet that day | AI or Mixed, before | now | Unverified, before | now |
|---|---|---|---|---|
| **AI** on YouTube (63) | 90% | 94% | 8% | 5% |
| **AI** famous fake photos (49, not the copies on the list) | 33% | 73% | 31% | 4% |
| **Real** news photos before 2020 (240) | 3% | under 1% | 26% | 2% |
| **Real** YouTube thumbnails before 2020 (151) | 7% | 4% | 22% | 6% |

| Larger test set | AI or Mixed, before | now | Unverified, before | now | Called real, before | now |
|---|---|---|---|---|---|---|
| **AI** (775) | 74% | 86% | 16% | 6% | 10% | 7% |
| **Real** (1,287) | 4% | 4% | 21% | 4% | 75% | 92% |
| **Joined** real + AI, made by us (80) | 25% | 61% (39% as Mixed) | 34% | 10% | 41% | 29% |

- The famous fakes: 22 of the 49 are found by the list of known fakes, the other 14 by the scan. 11 are still called real.
- The known-fake check blamed none of 3,908 real pictures, among them real photos of the same places and people (`bench/test_known.py`).
- Phone alone: AI caught 73% (was 58%), real wrongly flagged 3% (was 7%) on the larger set.
- Small AI edits in a real photo stay hard: about half pass as real.
- Videos (`bench/video_new.py`): 19 of 20 AI clips, 0 of 5 real ones flagged, 1 of 5 face swaps caught.

**Pictures, version of 23 December, for comparison.** On 23 December 2026 we trained the picture model again, with about 7,800 thumbnails, drawings, art and posters made by people,
because it called too many of them AI. Share called "Likely AI", on pictures used neither for training nor for setting the votes
(`bench/before_after.py`):

| | Laptop before | Laptop now | Phone alone before | Phone alone now |
|---|---|---|---|---|
| **Made by people:** thumbnails, drawings, art, posters (874) | 35.0% | 3.3% | 33.1% | 3.3% |
| **Real** YouTube search results (158) | 28.5% | 4.4% | 20.3% | 2.5% |
| **Real** Reddit pictures, as a feed shows them | 4.3% | 3.8% | 2.7% | 3.8% |
| **Real** Google Images (212) | 4.2% | 3.3% | 5.2% | 9.4% |
| **AI** on Reddit, as a feed shows them | 86.9% | 75.2% | 79.0% | 65.9% |
| **AI** with captions, bars and collages (150) | 86.0% | 78.0% | 74.7% | 70.7% |
| **AI** YouTube search results (105) | 84.8% | 63.8% | 66.7% | 39.0% |

The price is clear: it now misses more AI, most of all on YouTube. We chose this because a false alarm costs more trust than a miss.
Cartoons are still the weakest group: 6 of 29 were called AI on the laptop.

**Videos** are a very small test (`bench/video_both.py`): 19 of 20 AI clips (Sora 2, Veo 3) caught, 0 of 5 real selfie videos flagged,
and **0 of 5 face swaps caught** (it was 2 of 5 before). The threshold was chosen on these same clips, and training used other clips from
the same Veo 3 collection, so expect less in real life.

**Voices**, 515 clips (300 real, 215 synthetic from six commercial generators) from recordings kept out of training:

| Sound | AI voices caught, before our training | now | Real voices wrongly flagged, before | now |
|---|---|---|---|---|
| Clean | 159 of 215 | 169 | 8 of 300 | 0 |
| Internet call | 160 | 170 | 10 | 0 |
| Phone line | 176 | 180 | 15 | 0 |
| Internet call through the phone's own speaker | 44 | 119 | 9 | 0 |
| Phone line through the phone's own speaker | 69 | 130 | 13 | 0 |
| Internet call from across a table | 2 | 30 | 2 | 0 |

- Call sound, speaker and echo are simulated, not recorded from real phones. Keep the phone close.
- Training and test clips come from the same collection, so expect less on other voices. ElevenLabs is the hard one: 20 of 47 on clean sound.
- Outside that collection (`bench/voice_outside.py`): none of the 4 real selfie or face-swap clips with speech was flagged, but neither was
  any of the 10 Sora 2 and Veo 3 clips with speech. Speech made inside a video generator is not caught.
- A call needs two pieces of six seconds before it can raise an alert.

**Text** (`bench/text_length.py`), the same texts cut to different lengths. The settings were chosen on these texts:

| Words | AI caught | People wrongly flagged |
|---|---|---|
| 50 (now refused) | 5% | 7.3% |
| 120 | 52% | 3.3% |
| 160 | 71% | 1.6% |
| 200 | 95% | 0 of 29 |

## What it does not do
- It is evidence, not proof. Missed AI and wrongly flagged real posts both happen.
- Face swaps on real videos pass: only 1 of our 5 test clips was caught. That is why a video never says "Likely real", only "Unverified".
- Edits can hide an AI picture. Of the 11 AI pictures in the demo feed, 10 are caught untouched, 8 when saved at low quality or with grain
  added, 7 in black and white, 6 when turned sideways or shrunk and then saved at low quality. None of the 13 real ones was flagged after
  any of these edits (`bench/break_engine.py`).
- Drawings, animations and sound-wave graphics can be called AI, because they are not photos.
- Small AI edits inside a real photo can pass as real.
- Voices need at least 2 seconds of speech. Voice, calls and text need the laptop.
- Some apps refuse to share their sound. Chrome on Android does, YouTube and Google Photos allow it. While Voices is on, Android 15 can
  also hide an app's picture from the radar. When an app does both, Voices switches itself off and the pill says so.
- During a call the microphone also hears you. Let the caller do the talking.
- Text: English only.
- Voices was tested in Google Photos on the emulator with one computer voice. The laptop's phone call page was tested with simulated
  loudspeaker sound: two AI voices flagged, one real voice not. On Android the call check starts, waits, listens and stops as it should, but
  it has not yet heard a real voice there.
- When a call check finds an AI voice, the phone buzzes "AI" in Morse code, twice. "Try it without a call" listens to the sound nearby for two
  minutes. Both were tested on the emulator with a voice read from a file: 99% after 11 seconds. The emulator passed no microphone sound at
  all, in or out of a call. The laptop's microphone hardly hears the laptop's own speakers, so play a test voice from another device.
- The new TikTok reader (labels, evidence card) was tested on an emulator only. An older version had a first try on a real phone.
- Tested on an emulator, in Microsoft Edge, and for a first try on a real phone (Honor 50, MagicOS 7.1, 24 December 2026, TikTok). Accuracy was
  not measured on that phone. Not yet tested: the real X app, a real phone call, a real file with Content Credentials.
- `Reality Check.apk` is the version for real phones: `build-android.ps1 "-Pabis=arm64-v8a,armeabi-v7a"`. It does not start on the emulator,
  which needs the normal build.

## Data and licences
Pictures: OpenFake with its supplements (CC BY-NC 4.0, non-commercial). Edited photos: Goku-OpenLab (CC BY 4.0). Also AI Shorts thumbnails, infographics
(InfographicVQA) and book covers, whose rights stay with their makers. The larger model starts from DINOv3 (Meta's DINOv3 licence). Real video frames: Kinetics-400 (CC BY 4.0). AI video: 34data (Veo 3, Sora 2).
Made by people: Human-Art (`limingcv/HumanArt`), film posters, and YouTube
thumbnails, whose rights stay with their makers. We have not checked the licence of each of these, so this model is for this student project only.
Face swaps for testing: UniDataPro. Voices: garystafford/deepfake-audio-detection (CC BY 4.0).
Text: textsightai/ai-text-detection-benchmark-2026 (CC BY-SA 4.0).
Because OpenFake is non-commercial, the trained image model is for non-commercial use too.
