#include "rtgcore/audio_processor.hpp"

#include <algorithm>
#include <cmath>

namespace rtgcore {

namespace {

inline std::int16_t clamp_int16(std::int32_t value) noexcept {
    if (value > 32767) {
        return 32767;
    }
    if (value < -32768) {
        return -32768;
    }
    return static_cast<std::int16_t>(value);
}

}  // namespace

void scale_pcm16_volume(
    const std::int16_t* input,
    std::int16_t* output,
    std::size_t sample_count,
    int volume_percent) noexcept {
    if (input == nullptr || output == nullptr || sample_count == 0) {
        return;
    }
    const int clamped_vol = std::clamp(volume_percent, 0, 200);
    if (clamped_vol == 0) {
        std::fill(output, output + sample_count, static_cast<std::int16_t>(0));
        return;
    }
    if (clamped_vol == 100) {
        if (input != output) {
            std::copy(input, input + sample_count, output);
        }
        return;
    }

    // Fixed-point scaling with 10-bit fractional precision.
    const std::int32_t factor = (clamped_vol * 1024) / 100;
    for (std::size_t i = 0; i < sample_count; ++i) {
        const std::int32_t scaled = (static_cast<std::int32_t>(input[i]) * factor) >> 10;
        output[i] = clamp_int16(scaled);
    }
}

void mix_pcm16(
    const std::int16_t* a,
    const std::int16_t* b,
    std::int16_t* output,
    std::size_t sample_count) noexcept {
    if (a == nullptr || b == nullptr || output == nullptr || sample_count == 0) {
        return;
    }
    for (std::size_t i = 0; i < sample_count; ++i) {
        const std::int32_t sum = static_cast<std::int32_t>(a[i]) + static_cast<std::int32_t>(b[i]);
        output[i] = clamp_int16(sum);
    }
}

double compute_rms_level(const std::int16_t* input, std::size_t sample_count) noexcept {
    if (input == nullptr || sample_count == 0) {
        return 0.0;
    }
    double sum_sq = 0.0;
    for (std::size_t i = 0; i < sample_count; ++i) {
        const double normalized = static_cast<double>(input[i]) / 32768.0;
        sum_sq += normalized * normalized;
    }
    return std::min(1.0, std::sqrt(sum_sq / static_cast<double>(sample_count)));
}

}  // namespace rtgcore
