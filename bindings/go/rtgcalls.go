package rtgcalls

/*
#cgo CFLAGS: -I../../native/include
#cgo LDFLAGS: -L../../native/build -lrtgcore -Wl,-rpath,${SRCDIR}/../../native/build
#include "rtgcore/c_api.h"
#include <stdlib.h>
*/
import "C"
import (
	"errors"
	"sync"
	"unsafe"
)

func Version() string {
	return C.GoString(C.rtgcore_version())
}

func AbiVersion() uint32 {
	return uint32(C.rtgcore_abi_version())
}

type RingBuffer struct {
	mu     sync.Mutex
	handle *C.rtgcore_ring_buffer_t
}

func NewRingBuffer(capacity int) (*RingBuffer, error) {
	if capacity <= 0 {
		return nil, errors.New("capacity must be > 0")
	}
	h := C.rtgcore_ring_buffer_create(C.size_t(capacity))
	if h == nil {
		return nil, errors.New("failed to allocate RingBuffer")
	}
	return &RingBuffer{handle: h}, nil
}

func (rb *RingBuffer) Close() {
	rb.mu.Lock()
	defer rb.mu.Unlock()
	if rb.handle != nil {
		C.rtgcore_ring_buffer_destroy(rb.handle)
		rb.handle = nil
	}
}

func (rb *RingBuffer) Write(data []byte) int {
	rb.mu.Lock()
	defer rb.mu.Unlock()
	if rb.handle == nil || len(data) == 0 {
		return 0
	}
	return int(C.rtgcore_ring_buffer_write(rb.handle, (*C.uint8_t)(unsafe.Pointer(&data[0])), C.size_t(len(data))))
}

func (rb *RingBuffer) Read(maxLen int) []byte {
	rb.mu.Lock()
	defer rb.mu.Unlock()
	if rb.handle == nil || maxLen <= 0 {
		return nil
	}
	buf := make([]byte, maxLen)
	n := int(C.rtgcore_ring_buffer_read(rb.handle, (*C.uint8_t)(unsafe.Pointer(&buf[0])), C.size_t(maxLen)))
	return buf[:n]
}

func (rb *RingBuffer) Size() int {
	rb.mu.Lock()
	defer rb.mu.Unlock()
	if rb.handle == nil {
		return 0
	}
	return int(C.rtgcore_ring_buffer_size(rb.handle))
}

func ScalePcm16Volume(input []int16, volumePercent int) []int16 {
	if len(input) == 0 {
		return nil
	}
	out := make([]int16, len(input))
	C.rtgcore_scale_pcm16_volume(
		(*C.int16_t)(unsafe.Pointer(&input[0])),
		(*C.int16_t)(unsafe.Pointer(&out[0])),
		C.size_t(len(input)),
		C.int(volumePercent),
	)
	return out
}

func ComputeRmsLevel(input []int16) float64 {
	if len(input) == 0 {
		return 0
	}
	return float64(C.rtgcore_compute_rms_level((*C.int16_t)(unsafe.Pointer(&input[0])), C.size_t(len(input))))
}
