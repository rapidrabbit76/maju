package dev.yslee.maju

/** 최근 몇 초 동안 사람이 로봇 쪽을 보고 있었는지 기억한다. */
internal class Gaze {
    private val seen = ArrayDeque<Pair<Long, Boolean>>()

    @Synchronized
    fun add(at: Long, facing: Boolean) {
        seen.addLast(at to facing)
        while (at - seen.first().first > 15_000) seen.removeFirst()
    }

    /** 그때부터 지금까지 본 얼굴 가운데 3분의 2 넘게 로봇을 향했으면 true. */
    @Synchronized
    fun since(at: Long): Boolean {
        val part = seen.filter { it.first >= at }
        return part.size >= 2 && part.count { it.second } * 3 >= part.size * 2
    }
}
