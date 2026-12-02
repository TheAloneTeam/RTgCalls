dyn.load("rtgcore_r.so")

ver <- .Call("r_rtgcore_version")
stopifnot(ver == "0.1.0")

abi <- .Call("r_rtgcore_abi_version")
stopifnot(abi == 1L)

msg <- charToRaw("hello-r")
res <- .Call("r_rtgcore_ring_buffer_roundtrip", 32L, msg)
stopifnot(identical(res, msg))

rms <- .Call("r_rtgcore_compute_rms", c(1000L, -1000L))
stopifnot(rms > 0.0)

cat("All R RTgCore tests passed.\n")
