use std::ffi::CStr;
use std::os::raw::{c_char, c_double, c_int};

#[repr(C)]
pub struct RtgcoreRingBufferOpaque {
    _private: [u8; 0],
}

extern "C" {
    fn rtgcore_version() -> *const c_char;
    fn rtgcore_abi_version() -> u32;
    fn rtgcore_ring_buffer_create(capacity: usize) -> *mut RtgcoreRingBufferOpaque;
    fn rtgcore_ring_buffer_destroy(rb: *mut RtgcoreRingBufferOpaque);
    fn rtgcore_ring_buffer_write(rb: *mut RtgcoreRingBufferOpaque, data: *const u8, len: usize) -> usize;
    fn rtgcore_ring_buffer_read(rb: *mut RtgcoreRingBufferOpaque, out: *mut u8, len: usize) -> usize;
    fn rtgcore_ring_buffer_size(rb: *const RtgcoreRingBufferOpaque) -> usize;
    fn rtgcore_scale_pcm16_volume(input: *const i16, output: *mut i16, sample_count: usize, volume_percent: c_int);
    fn rtgcore_compute_rms_level(input: *const i16, sample_count: usize) -> c_double;
}

pub fn version() -> &'static str {
    unsafe { CStr::from_ptr(rtgcore_version()).to_str().unwrap_or("unknown") }
}

pub fn abi_version() -> u32 {
    unsafe { rtgcore_abi_version() }
}

pub struct RingBuffer {
    ptr: *mut RtgcoreRingBufferOpaque,
}

unsafe impl Send for RingBuffer {}
unsafe impl Sync for RingBuffer {}

impl RingBuffer {
    pub fn new(capacity: usize) -> Result<Self, &'static str> {
        if capacity == 0 {
            return Err("capacity must be > 0");
        }
        let ptr = unsafe { rtgcore_ring_buffer_create(capacity) };
        if ptr.is_null() {
            return Err("failed to allocate RingBuffer");
        }
        Ok(Self { ptr })
    }

    pub fn write(&self, data: &[u8]) -> usize {
        if data.is_empty() {
            return 0;
        }
        unsafe { rtgcore_ring_buffer_write(self.ptr, data.as_ptr(), data.len()) }
    }

    pub fn read(&self, max_len: usize) -> Vec<u8> {
        let mut buf = vec![0u8; max_len];
        let n = unsafe { rtgcore_ring_buffer_read(self.ptr, buf.as_mut_ptr(), max_len) };
        buf.truncate(n);
        buf
    }

    pub fn size(&self) -> usize {
        unsafe { rtgcore_ring_buffer_size(self.ptr) }
    }
}

impl Drop for RingBuffer {
    fn drop(&mut self) {
        if !self.ptr.is_null() {
            unsafe { rtgcore_ring_buffer_destroy(self.ptr) };
            self.ptr = std::ptr::null_mut();
        }
    }
}

pub fn scale_pcm16_volume(input: &[i16], volume_percent: i32) -> Vec<i16> {
    let mut out = vec![0i16; input.len()];
    if !input.is_empty() {
        unsafe { rtgcore_scale_pcm16_volume(input.as_ptr(), out.as_mut_ptr(), input.len(), volume_percent) };
    }
    out
}

pub fn compute_rms_level(input: &[i16]) -> f64 {
    if input.is_empty() {
        return 0.0;
    }
    unsafe { rtgcore_compute_rms_level(input.as_ptr(), input.len()) }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_rtgcore_rust_ffi() {
        assert_eq!(version(), "0.1.0");
        assert_eq!(abi_version(), 1);
        let rb = RingBuffer::new(32).unwrap();
        assert_eq!(rb.write(b"hello-rust"), 10);
        assert_eq!(rb.size(), 10);
        assert_eq!(rb.read(10), b"hello-rust");
        let scaled = scale_pcm16_volume(&[1000, -1000], 50);
        assert_eq!(scaled, vec![500, -500]);
        assert!(compute_rms_level(&[1000, -1000]) > 0.0);
    }
}
