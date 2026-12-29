# Make a face

A few pictures and one text file in a zip become a face for Maju. You don't write any code.

## The quick way

1. Download a sample zip in the console under **Face and motion → Picture faces**.
2. Unzip it and replace the pictures with yours. Keep the file names.
3. Change `name` in `face.json`.
4. Zip it again and press **Add zip**.

If something is wrong, Maju names the file and the problem.

## Two kinds

| Kind | Choose it when | Expressions |
|---|---|---|
| `eyes` | One or two eye pictures are enough | Maju makes them by moving lids, size and tilt |
| `full` | You want your picture to fill the whole phone | You add a picture for each one |

Use only one of them in `face.json`.

## Eye pictures

```
my-face.zip
  face.json
  eye.png
  pupil.png
  closed.png
```

```
{
  "maju": 1,
  "name": "Cookie",
  "background": "#1a1210",
  "tint": "#ffbe4a",
  "eyes": {
    "eye": "eye.png",
    "pupil": "pupil.png",
    "closed": "closed.png",
    "size": 1,
    "gap": 1.15,
    "gaze": 0.16
  },
  "moods": {
    "love": { "eye": "heart.png" }
  }
}
```

Only `eye` is required.

| Name | Meaning |
|---|---|
| `eye` | The left eye. The right eye is its mirror image |
| `right` | Add this only if the right eye looks different |
| `pupil` | Follows people. It shows only where the eye picture is |
| `closed`, `closed_right` | A closed eye. Without it, the eye is squeezed flat to blink |
| `mouth` | The mouth at rest |
| `talk` | The open mouth while talking |
| `size` | Eye size, 0.5 to 1.8. Default 1 |
| `gap` | Distance between the eyes, 0.7 to 2. Default 1.12 |
| `gaze` | How far the pupil moves, 0 to 0.4. Default 0.16 |
| `lids` | `false` stops Maju from cutting the eye with lids |

The pupil and the mouth use the same scale as `eye`. If `eye` is 400 pixels wide and `pupil` is 200, the pupil is half as wide as the eye.

A picture in `moods` is used as it is, without lids or stretching. You can replace `eye`, `right`, `pupil`, `closed`, `closed_right`, `mouth` and `talk`.

## The whole screen

```
{
  "maju": 1,
  "name": "Retro TV",
  "background": "#081622",
  "fit": "cover",
  "full": {
    "image": ["idle-1.png", "idle-2.png"],
    "fps": 1,
    "blink": "blink.png",
    "talk": ["talk-1.png", "talk-2.png"]
  },
  "moods": {
    "happy": "happy.png",
    "asleep": { "image": ["sleep-1.png", "sleep-2.png"], "fps": 1 }
  }
}
```

| Name | Meaning |
|---|---|
| `image` | One picture, or up to 24 that play in order |
| `fps` | Pictures per second, 1 to 24. Default 8 |
| `blink` | The moment of a blink |
| `talk` | Pictures that alternate while Maju talks |
| `fit` | `cover` fills the screen and crops. `contain` shows the whole picture |

An expression without a picture uses the ones in `full`. Subtitles appear over the picture without moving it. Under **Face and motion**, you can hide subtitles or change their size, background color, and opacity. Set the opacity to 0% for a transparent background.

About 1560 × 720 works well. Screens differ, so keep eyes and mouth inside the middle 70%. When the phone turns to portrait and the sides would be cropped too much, Maju shrinks the picture and fills the rest with `background`.

## Expression names

`neutral`, `happy`, `love`, `surprised`, `sad`, `angry`, `thinking`, `sleepy`, `excited`, `shy`, `dizzy`, `wink`, `bored`, `suspicious`, `proud`, `cry`, `hot` when the motors are warm, and `asleep` when the room is dark

## Values for both kinds

| Name | Meaning |
|---|---|
| `maju` | Format number. It is 1 |
| `name` | Up to 20 characters |
| `author` | Optional |
| `background` | Color behind the face. Default `#000000` |
| `backdrop` | Picture behind the face. It fills the screen |
| `tint` | Color for shapes without a picture, such as hearts and spirals, and for the mouth |

## Limits

- 20 MB per zip, 80 files, 80 MB unzipped
- PNG, WebP or JPEG. Use PNG or WebP for transparency
- Eye pictures over 640 pixels and screen pictures over 1600 pixels are scaled down
- 24 million pixels in total, about 21 pictures at 1560 × 720
- 20 faces

Zips from other people are safe to add. Maju reads the pictures, saves new copies and drops every other file.
