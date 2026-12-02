package io.github.thealoneteam.rtgcalls

fun main() {
    check(RTgCore.version().isNotEmpty()) { "Unexpected version: ${RTgCore.version()}" }
    check(RTgCore.abiVersion() == 1) { "Unexpected ABI version: ${RTgCore.abiVersion()}" }

    RTgCore(32).use { rb ->
        val payload = "hello-kotlin".toByteArray()
        check(rb.write(payload) == payload.size) { "Write size mismatch" }
        check(rb.size() == payload.size) { "Buffer size mismatch" }
        check(String(rb.read(payload.size)) == "hello-kotlin") { "Read payload mismatch" }
    }

    val scaled = RTgCore.scalePcm16Volume(shortArrayOf(1000, -1000), 50)
    check(scaled[0] == 500.toShort() && scaled[1] == (-500).toShort()) { "Volume scale mismatch" }
    check(RTgCore.computeRmsLevel(shortArrayOf(1000, -1000)) > 0.0) { "RMS mismatch" }

    println("All Kotlin/JNI RTgCore tests passed.")
}
