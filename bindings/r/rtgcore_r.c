#include <R.h>
#include <Rinternals.h>
#include "rtgcore/c_api.h"

SEXP r_rtgcore_version(void) {
    return Rf_mkString(rtgcore_version());
}

SEXP r_rtgcore_abi_version(void) {
    return Rf_ScalarInteger((int)rtgcore_abi_version());
}

SEXP r_rtgcore_ring_buffer_roundtrip(SEXP capacity_sexp, SEXP data_sexp) {
    int cap = INTEGER(capacity_sexp)[0];
    if (cap <= 0) {
        return Rf_ScalarLogical(0);
    }
    rtgcore_ring_buffer_t* rb = rtgcore_ring_buffer_create((size_t)cap);
    if (rb == NULL) {
        return Rf_ScalarLogical(0);
    }
    const Rbyte* raw = RAW(data_sexp);
    size_t len = (size_t)LENGTH(data_sexp);
    size_t written = rtgcore_ring_buffer_write(rb, raw, len);
    size_t sz = rtgcore_ring_buffer_size(rb);

    SEXP out = PROTECT(Rf_allocVector(RAWSXP, (R_xlen_t)len));
    size_t read_n = rtgcore_ring_buffer_read(rb, RAW(out), len);
    rtgcore_ring_buffer_destroy(rb);

    if (written != len || sz != len || read_n != len) {
        UNPROTECT(1);
        return Rf_ScalarLogical(0);
    }
    UNPROTECT(1);
    return out;
}

SEXP r_rtgcore_compute_rms(SEXP samples_sexp) {
    int n = LENGTH(samples_sexp);
    int* ptr = INTEGER(samples_sexp);
    int16_t* buf = (int16_t*)R_alloc((size_t)n, sizeof(int16_t));
    for (int i = 0; i < n; ++i) {
        buf[i] = (int16_t)ptr[i];
    }
    return Rf_ScalarReal(rtgcore_compute_rms_level(buf, (size_t)n));
}
