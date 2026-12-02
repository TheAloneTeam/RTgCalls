#include <jni.h>
#include <cstdint>
#include <vector>
#include "rtgcore/c_api.h"

extern "C" {

JNIEXPORT jstring JNICALL
Java_io_github_thealoneteam_rtgcalls_RTgCore_version(JNIEnv* env, jclass) {
    return env->NewStringUTF(rtgcore_version());
}

JNIEXPORT jint JNICALL
Java_io_github_thealoneteam_rtgcalls_RTgCore_abiVersion(JNIEnv*, jclass) {
    return static_cast<jint>(rtgcore_abi_version());
}

JNIEXPORT jlong JNICALL
Java_io_github_thealoneteam_rtgcalls_RTgCore_ringBufferCreate(JNIEnv*, jclass, jint capacity) {
    return reinterpret_cast<jlong>(rtgcore_ring_buffer_create(static_cast<size_t>(capacity)));
}

JNIEXPORT void JNICALL
Java_io_github_thealoneteam_rtgcalls_RTgCore_ringBufferDestroy(JNIEnv*, jclass, jlong handle) {
    rtgcore_ring_buffer_destroy(reinterpret_cast<rtgcore_ring_buffer_t*>(handle));
}

JNIEXPORT jint JNICALL
Java_io_github_thealoneteam_rtgcalls_RTgCore_ringBufferWrite(JNIEnv* env, jclass, jlong handle, jbyteArray data) {
    jsize len = env->GetArrayLength(data);
    jbyte* ptr = env->GetByteArrayElements(data, nullptr);
    size_t n = rtgcore_ring_buffer_write(
        reinterpret_cast<rtgcore_ring_buffer_t*>(handle),
        reinterpret_cast<const uint8_t*>(ptr),
        static_cast<size_t>(len));
    env->ReleaseByteArrayElements(data, ptr, JNI_ABORT);
    return static_cast<jint>(n);
}

JNIEXPORT jbyteArray JNICALL
Java_io_github_thealoneteam_rtgcalls_RTgCore_ringBufferRead(JNIEnv* env, jclass, jlong handle, jint maxLen) {
    std::vector<uint8_t> buf(static_cast<size_t>(maxLen));
    size_t n = rtgcore_ring_buffer_read(
        reinterpret_cast<rtgcore_ring_buffer_t*>(handle), buf.data(), buf.size());
    jbyteArray out = env->NewByteArray(static_cast<jsize>(n));
    env->SetByteArrayRegion(out, 0, static_cast<jsize>(n), reinterpret_cast<const jbyte*>(buf.data()));
    return out;
}

JNIEXPORT jint JNICALL
Java_io_github_thealoneteam_rtgcalls_RTgCore_ringBufferSize(JNIEnv*, jclass, jlong handle) {
    return static_cast<jint>(rtgcore_ring_buffer_size(reinterpret_cast<rtgcore_ring_buffer_t*>(handle)));
}

JNIEXPORT jshortArray JNICALL
Java_io_github_thealoneteam_rtgcalls_RTgCore_scalePcm16Volume(
    JNIEnv* env, jclass, jshortArray input, jint volumePercent) {
    jsize len = env->GetArrayLength(input);
    jshort* in_ptr = env->GetShortArrayElements(input, nullptr);
    std::vector<int16_t> out_buf(static_cast<size_t>(len));
    rtgcore_scale_pcm16_volume(
        reinterpret_cast<const int16_t*>(in_ptr), out_buf.data(), static_cast<size_t>(len), volumePercent);
    env->ReleaseShortArrayElements(input, in_ptr, JNI_ABORT);
    jshortArray out = env->NewShortArray(len);
    env->SetShortArrayRegion(out, 0, len, reinterpret_cast<const jshort*>(out_buf.data()));
    return out;
}

JNIEXPORT jdouble JNICALL
Java_io_github_thealoneteam_rtgcalls_RTgCore_computeRmsLevel(JNIEnv* env, jclass, jshortArray input) {
    jsize len = env->GetArrayLength(input);
    jshort* in_ptr = env->GetShortArrayElements(input, nullptr);
    double rms = rtgcore_compute_rms_level(reinterpret_cast<const int16_t*>(in_ptr), static_cast<size_t>(len));
    env->ReleaseShortArrayElements(input, in_ptr, JNI_ABORT);
    return static_cast<jdouble>(rms);
}

}  // extern "C"
