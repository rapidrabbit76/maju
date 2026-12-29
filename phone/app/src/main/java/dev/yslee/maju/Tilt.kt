package dev.yslee.maju

import kotlin.math.acos
import kotlin.math.sqrt

/** 팔이 가만히 있을 때 사람이 폰을 기울이거나 흔드는 것을 안다. */
internal class Tilt {
    private var base: FloatArray? = null
    private var restUntil = 0L
    private val jolts = ArrayDeque<Long>()

    fun reset() {
        base = null
        jolts.clear()
    }

    /** 중력 방향이 평소보다 30도 넘게 바뀌면 한 번 true. 그 자세가 이어지면 그것이 새 평소가 된다. */
    fun leans(now: Long, g: FloatArray): Boolean {
        val before = base ?: g.copyOf().also { base = it }
        val dot = (0..2).sumOf { (before[it] * g[it]).toDouble() }
        val size = sqrt((0..2).sumOf { (before[it] * before[it]).toDouble() } * (0..2).sumOf { (g[it] * g[it]).toDouble() })
        val angle = Math.toDegrees(acos((dot / maxOf(size, 1e-6)).coerceIn(-1.0, 1.0)))
        for (i in 0..2) before[i] += (g[i] - before[i]) * .01f
        if (angle < 30 || now < restUntil) return false
        restUntil = now + 6000
        return true
    }

    /** 1.5초 안에 다섯 번 세게 흔들리면 true. */
    fun shaken(now: Long, force: Float): Boolean {
        if (force < 9 || jolts.isNotEmpty() && now - jolts.last() < 80) return false
        jolts.addLast(now)
        while (now - jolts.first() > 1500) jolts.removeFirst()
        if (jolts.size < 5) return false
        jolts.clear()
        restUntil = now + 6000
        return true
    }
}
