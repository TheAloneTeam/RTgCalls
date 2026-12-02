<?php
declare(strict_types=1);

$libPath = realpath(__DIR__ . '/../../native/build/librtgcore.so');
if ($libPath === false) {
    fwrite(STDERR, "librtgcore.so not found\n");
    exit(1);
}

$ffi = FFI::cdef("
    const char* rtgcore_version(void);
    uint32_t rtgcore_abi_version(void);
    void* rtgcore_ring_buffer_create(size_t capacity);
    void rtgcore_ring_buffer_destroy(void* rb);
    size_t rtgcore_ring_buffer_write(void* rb, const uint8_t* data, size_t len);
    size_t rtgcore_ring_buffer_read(void* rb, uint8_t* out, size_t len);
    size_t rtgcore_ring_buffer_size(const void* rb);
    void rtgcore_scale_pcm16_volume(const int16_t* input, int16_t* output, size_t sample_count, int volume_percent);
    double rtgcore_compute_rms_level(const int16_t* input, size_t sample_count);
", $libPath);

if (strlen($ffi->rtgcore_version()) === 0) {
    throw new RuntimeException('Version mismatch');
}
if ($ffi->rtgcore_abi_version() !== 1) {
    throw new RuntimeException('ABI mismatch');
}
if ($ffi->rtgcore_ring_buffer_create(0) !== null) {
    throw new RuntimeException('Expected null for zero capacity');
}

$rb = $ffi->rtgcore_ring_buffer_create(32);
if ($rb === null) {
    throw new RuntimeException('Allocation failed');
}

$msg = 'hello-php';
$len = strlen($msg);
$inBuf = FFI::new("uint8_t[$len]");
FFI::memcpy($inBuf, $msg, $len);

if ($ffi->rtgcore_ring_buffer_write($rb, $inBuf, $len) !== $len) {
    throw new RuntimeException('Write failed');
}
if ($ffi->rtgcore_ring_buffer_size($rb) !== $len) {
    throw new RuntimeException('Size mismatch');
}

$outBuf = FFI::new("uint8_t[$len]");
$read = $ffi->rtgcore_ring_buffer_read($rb, $outBuf, $len);
if ($read !== $len || FFI::string($outBuf, $read) !== $msg) {
    throw new RuntimeException('Read mismatch');
}

$ffi->rtgcore_ring_buffer_destroy($rb);

$pcmIn = FFI::new('int16_t[2]');
$pcmIn[0] = 1000;
$pcmIn[1] = -1000;
$pcmOut = FFI::new('int16_t[2]');
$ffi->rtgcore_scale_pcm16_volume($pcmIn, $pcmOut, 2, 50);
if ($pcmOut[0] !== 500 || $pcmOut[1] !== -500) {
    throw new RuntimeException('Volume scale mismatch');
}
if ($ffi->rtgcore_compute_rms_level($pcmIn, 2) <= 0.0) {
    throw new RuntimeException('RMS mismatch');
}

echo "All PHP FFI RTgCore tests passed.\n";
