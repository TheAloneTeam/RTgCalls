#pragma once

#include <cstddef>
#include <cstdint>

namespace rtgcore {

/**
 * Scale signed 16-bit PCM samples by `volume_percent` (0..200) with saturation.
 */
void scale_pcm16_volume(
    const std::int16_t* input,
    std::int16_t* output,
    std::size_t sample_count,
    int volume_percent) noexcept;

/**
 * Mix two signed 16-bit PCM buffers with saturation.
 */
void mix_pcm16(
    const std::int16_t* a,
    const std::int16_t* b,
    std::int16_t* output,
    std::size_t sample_count) noexcept;

/**
 * Compute normalized RMS level in [0.0, 1.0] for signed 16-bit PCM samples.
 */
double compute_rms_level(const std::int16_t* input, std::size_t sample_count) noexcept;

}  // namespace rtgcore
