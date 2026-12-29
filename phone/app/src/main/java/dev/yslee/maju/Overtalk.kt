package dev.yslee.maju

import kotlin.math.max

/** 스피커로 내는 소리가 마이크에 얼마나 크게 돌아오는지 익혀 두고, 그보다 뚜렷이 큰 소리만 사람 말로 친다. */
internal class Overtalk {
    /** 낸 소리 크기에 견준 돌아온 소리의 크기. 폰마다 달라서 말할 때마다 조금씩 맞춘다. */
    var gain = .5f
        private set
    private var frames = 0
    private var run = 0

    fun reset() {
        frames = 0
        run = 0
    }

    /** 40 ms마다 부른다. 사람이 말하는 것이 분명해지면 true. */
    fun hear(level: Float, played: Float): Boolean {
        frames++
        val echo = gain * played
        val over = level > max(echo * 2.2f, 700f)
        if (played > 200) {
            val now = level / played
            gain += (now - gain) * if (over) .004f else if (now > gain) .1f else if (gain > .2f) .03f else .004f
        }
        // 막 말하기 시작했을 때는 아직 얼마나 돌아오는지 모른다.
        run = if (over && frames > 10) run + 1 else max(run - 2, 0)
        return run >= 6
    }
}
