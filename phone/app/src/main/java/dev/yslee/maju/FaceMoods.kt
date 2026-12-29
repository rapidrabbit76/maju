package dev.yslee.maju

/** 표정 하나를 이루는 값의 자리. 모두 숫자라서 어떤 표정끼리도 부드럽게 이어진다. */
internal object Part {
    /** 기본 크기에 대한 비율. */
    const val W = 0
    const val H = 1
    /** 안쪽이 내려가면 +. */
    const val SLANT = 2
    /** 아래에서 둥글게 차오르는 정도. */
    const val SMILE = 3
    /** 위아래 눈꺼풀이 가리는 비율. */
    const val LID = 4
    const val LOW = 5
    /** 표정이 원하는 시선. */
    const val GX = 6
    const val GY = 7
    const val PUPIL = 8
    /** 고양이 눈동자가 둥글게 열린 정도. */
    const val SLIT = 9
    /** 감은 눈. +면 웃는 ∩, -면 자는 ∪. */
    const val ARCH_L = 10
    const val ARCH_R = 11
    /** 질끈 감은 > <. */
    const val SQUEEZE = 12
    /** 오른쪽 눈만 더 뜨거나(+) 덜 뜨는(-) 정도. */
    const val ODD = 13
    const val ROLL = 14
    const val PINK = 15
    const val HEAT = 16
    const val BLUSH = 17
    const val HEARTS = 18
    const val HEART_EYE = 19
    const val STARS = 20
    const val SPIRAL = 21
    const val TEARS = 22
    const val SWEAT = 23
    const val STEAM = 24
    const val DOTS = 25
    const val SNORE = 26
    const val PANT = 27
    const val COUNT = 28
}

private fun pose(w: Float = 1f, h: Float = 1f, slant: Float = 0f, smile: Float = 0f, lid: Float = 0f, low: Float = 0f,
    gx: Float = 0f, gy: Float = 0f, pupil: Float = 1f, slit: Float = .2f, left: Float = 0f, right: Float = 0f,
    squeeze: Float = 0f, odd: Float = 0f, roll: Float = 0f, pink: Float = 0f, heat: Float = 0f, blush: Float = 0f,
    hearts: Float = 0f, heartEye: Float = 0f, stars: Float = 0f, spiral: Float = 0f, tears: Float = 0f, sweat: Float = 0f,
    steam: Float = 0f, dots: Float = 0f, snore: Float = 0f, pant: Float = 0f) =
    floatArrayOf(w, h, slant, smile, lid, low, gx, gy, pupil, slit, left, right, squeeze, odd, roll, pink, heat, blush,
        hearts, heartEye, stars, spiral, tears, sweat, steam, dots, snore, pant)

internal val FACE_MOODS = linkedMapOf(
    "neutral" to pose(),
    "happy" to pose(1.08f, .9f, smile = .5f, slit = .55f),
    "love" to pose(1.12f, 1f, smile = .34f, slit = .8f, pink = 1f, hearts = 1f, heartEye = 1f, blush = .7f),
    "surprised" to pose(1.12f, 1.2f, pupil = .62f, slit = 0f),
    "sad" to pose(.95f, .85f, slant = -.32f, lid = .1f, gy = .4f, pupil = 1.1f, slit = .7f),
    "angry" to pose(1f, .8f, slant = .36f, lid = .04f, pupil = .85f, slit = 0f),
    "thinking" to pose(.95f, .76f, lid = .1f, gx = .4f, gy = -.75f, odd = .16f, roll = -2.5f, dots = 1f),
    "sleepy" to pose(1f, .6f, slant = -.14f, lid = .4f, gy = .35f, slit = .4f, odd = -.16f, snore = 1f),
    "excited" to pose(1.14f, 1.1f, smile = .2f, pupil = 1.2f, slit = 1f, stars = 1f),
    "shy" to pose(.9f, .74f, smile = .3f, gx = -.6f, gy = .5f, slit = .7f, roll = 4f, blush = 1f),
    "dizzy" to pose(1f, .95f, spiral = 1f),
    "wink" to pose(1.05f, .95f, smile = .26f, right = 1f, roll = 5f, slit = .6f),
    "bored" to pose(1.02f, .72f, lid = .5f, gx = .6f, gy = .1f),
    "suspicious" to pose(1.06f, .62f, slant = .1f, lid = .28f, low = .16f, odd = -.3f, gx = .5f, pupil = .85f, slit = 0f, roll = 2f),
    "proud" to pose(1.08f, .95f, gy = -.55f, left = 1f, right = 1f, roll = -3f, stars = .45f),
    "cry" to pose(1f, .92f, slant = -.3f, lid = .08f, low = .12f, gy = .1f, pupil = 1.2f, slit = .9f, tears = 1f),
    "hot" to pose(1f, .66f, slant = -.24f, lid = .3f, gy = .3f, heat = 1f, sweat = 1f, steam = 1f, pant = 1f, slit = .3f))

/** 밖에는 알리지 않는 표정. */
internal val FACE_ASLEEP = pose(1f, .8f, gy = .35f, left = -1f, right = -1f, snore = 1f)
internal val FACE_FLINCH = pose(1.05f, .8f, squeeze = 1f)

/** 짧은 눈짓과 걸리는 시간(ms). */
internal val FACE_MOTIONS = linkedMapOf(
    "blink" to 190L, "double_blink" to 460L, "wink" to 620L, "roll" to 1200L, "look_around" to 2100L, "squint" to 1000L,
    "widen" to 800L, "bounce" to 1000L, "shake" to 700L, "sparkle" to 1800L, "hearts" to 2200L, "tears" to 2600L)
