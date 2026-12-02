#include <node_api.h>

#include <cstdint>
#include <cstring>
#include <vector>

#include "rtgcore/c_api.h"

namespace {

napi_value ThrowError(napi_env env, const char* msg) {
    napi_throw_error(env, nullptr, msg);
    return nullptr;
}

void FinalizeRingBuffer(napi_env /*env*/, void* data, void* /*hint*/) {
    auto* rb = static_cast<rtgcore_ring_buffer_t*>(data);
    rtgcore_ring_buffer_destroy(rb);
}

napi_value Version(napi_env env, napi_callback_info /*info*/) {
    napi_value out;
    napi_create_string_utf8(env, rtgcore_version(), NAPI_AUTO_LENGTH, &out);
    return out;
}

napi_value AbiVersion(napi_env env, napi_callback_info /*info*/) {
    napi_value out;
    napi_create_uint32(env, rtgcore_abi_version(), &out);
    return out;
}

napi_value RingBufferCreate(napi_env env, napi_callback_info info) {
    size_t argc = 1;
    napi_value args[1];
    napi_get_cb_info(env, info, &argc, args, nullptr, nullptr);
    if (argc < 1) {
        return ThrowError(env, "capacity argument required");
    }
    uint32_t capacity = 0;
    if (napi_get_value_uint32(env, args[0], &capacity) != napi_ok || capacity == 0) {
        return ThrowError(env, "capacity must be a positive integer");
    }
    rtgcore_ring_buffer_t* rb = rtgcore_ring_buffer_create(capacity);
    if (rb == nullptr) {
        return ThrowError(env, "failed to allocate RingBuffer");
    }
    napi_value ext;
    napi_create_external(env, rb, FinalizeRingBuffer, nullptr, &ext);
    return ext;
}

napi_value RingBufferWrite(napi_env env, napi_callback_info info) {
    size_t argc = 2;
    napi_value args[2];
    napi_get_cb_info(env, info, &argc, args, nullptr, nullptr);
    if (argc < 2) {
        return ThrowError(env, "handle and Buffer required");
    }
    void* ptr = nullptr;
    if (napi_get_value_external(env, args[0], &ptr) != napi_ok || ptr == nullptr) {
        return ThrowError(env, "invalid RingBuffer handle");
    }
    void* buf = nullptr;
    size_t len = 0;
    if (napi_get_buffer_info(env, args[1], &buf, &len) != napi_ok) {
        return ThrowError(env, "second argument must be a Buffer");
    }
    size_t written = rtgcore_ring_buffer_write(
        static_cast<rtgcore_ring_buffer_t*>(ptr),
        static_cast<const uint8_t*>(buf),
        len);
    napi_value out;
    napi_create_uint32(env, static_cast<uint32_t>(written), &out);
    return out;
}

napi_value RingBufferRead(napi_env env, napi_callback_info info) {
    size_t argc = 2;
    napi_value args[2];
    napi_get_cb_info(env, info, &argc, args, nullptr, nullptr);
    if (argc < 2) {
        return ThrowError(env, "handle and length required");
    }
    void* ptr = nullptr;
    if (napi_get_value_external(env, args[0], &ptr) != napi_ok || ptr == nullptr) {
        return ThrowError(env, "invalid RingBuffer handle");
    }
    uint32_t max_len = 0;
    if (napi_get_value_uint32(env, args[1], &max_len) != napi_ok) {
        return ThrowError(env, "length must be a non-negative integer");
    }
    std::vector<uint8_t> tmp(max_len);
    size_t n = rtgcore_ring_buffer_read(
        static_cast<rtgcore_ring_buffer_t*>(ptr),
        tmp.data(),
        max_len);
    void* out_ptr = nullptr;
    napi_value out_buf;
    napi_create_buffer_copy(env, n, tmp.data(), &out_ptr, &out_buf);
    return out_buf;
}

napi_value RingBufferSize(napi_env env, napi_callback_info info) {
    size_t argc = 1;
    napi_value args[1];
    napi_get_cb_info(env, info, &argc, args, nullptr, nullptr);
    void* ptr = nullptr;
    if (argc < 1 || napi_get_value_external(env, args[0], &ptr) != napi_ok || ptr == nullptr) {
        return ThrowError(env, "invalid RingBuffer handle");
    }
    napi_value out;
    napi_create_uint32(
        env, static_cast<uint32_t>(rtgcore_ring_buffer_size(static_cast<rtgcore_ring_buffer_t*>(ptr))), &out);
    return out;
}

napi_value ScalePcm16Volume(napi_env env, napi_callback_info info) {
    size_t argc = 2;
    napi_value args[2];
    napi_get_cb_info(env, info, &argc, args, nullptr, nullptr);
    if (argc < 2) {
        return ThrowError(env, "Buffer and volumePercent required");
    }
    void* buf = nullptr;
    size_t len = 0;
    if (napi_get_buffer_info(env, args[0], &buf, &len) != napi_ok || (len % 2) != 0) {
        return ThrowError(env, "first argument must be a PCM16 Buffer (even byte length)");
    }
    int32_t volume = 100;
    if (napi_get_value_int32(env, args[1], &volume) != napi_ok) {
        return ThrowError(env, "volumePercent must be an integer");
    }
    std::vector<int16_t> out_samples(len / 2);
    rtgcore_scale_pcm16_volume(
        static_cast<const int16_t*>(buf), out_samples.data(), len / 2, volume);
    void* out_ptr = nullptr;
    napi_value out_buf;
    napi_create_buffer_copy(env, len, out_samples.data(), &out_ptr, &out_buf);
    return out_buf;
}

napi_value ComputeRmsLevel(napi_env env, napi_callback_info info) {
    size_t argc = 1;
    napi_value args[1];
    napi_get_cb_info(env, info, &argc, args, nullptr, nullptr);
    if (argc < 1) {
        return ThrowError(env, "PCM16 Buffer required");
    }
    void* buf = nullptr;
    size_t len = 0;
    if (napi_get_buffer_info(env, args[0], &buf, &len) != napi_ok || (len % 2) != 0) {
        return ThrowError(env, "argument must be a PCM16 Buffer (even byte length)");
    }
    double rms = rtgcore_compute_rms_level(static_cast<const int16_t*>(buf), len / 2);
    napi_value out;
    napi_create_double(env, rms, &out);
    return out;
}

napi_value Init(napi_env env, napi_value exports) {
    rtgcore_init();
    napi_property_descriptor props[] = {
        {"version", nullptr, Version, nullptr, nullptr, nullptr, napi_default, nullptr},
        {"abiVersion", nullptr, AbiVersion, nullptr, nullptr, nullptr, napi_default, nullptr},
        {"ringBufferCreate", nullptr, RingBufferCreate, nullptr, nullptr, nullptr, napi_default, nullptr},
        {"ringBufferWrite", nullptr, RingBufferWrite, nullptr, nullptr, nullptr, napi_default, nullptr},
        {"ringBufferRead", nullptr, RingBufferRead, nullptr, nullptr, nullptr, napi_default, nullptr},
        {"ringBufferSize", nullptr, RingBufferSize, nullptr, nullptr, nullptr, napi_default, nullptr},
        {"scalePcm16Volume", nullptr, ScalePcm16Volume, nullptr, nullptr, nullptr, napi_default, nullptr},
        {"computeRmsLevel", nullptr, ComputeRmsLevel, nullptr, nullptr, nullptr, napi_default, nullptr},
    };
    napi_define_properties(env, exports, sizeof(props) / sizeof(props[0]), props);
    return exports;
}

NAPI_MODULE(NODE_GYP_MODULE_NAME, Init)

}  // namespace
