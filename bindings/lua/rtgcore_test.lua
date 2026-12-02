local ffi = require("ffi")

ffi.cdef[[
  const char* rtgcore_version(void);
  uint32_t rtgcore_abi_version(void);
  void* rtgcore_ring_buffer_create(size_t capacity);
  void rtgcore_ring_buffer_destroy(void* rb);
  size_t rtgcore_ring_buffer_write(void* rb, const uint8_t* data, size_t len);
  size_t rtgcore_ring_buffer_read(void* rb, uint8_t* out, size_t len);
  size_t rtgcore_ring_buffer_size(const void* rb);
]]

local lib = ffi.load("../../native/build/librtgcore.so")
assert(ffi.string(lib.rtgcore_version()) == "0.1.0")
assert(lib.rtgcore_abi_version() == 1)

local rb = lib.rtgcore_ring_buffer_create(32)
assert(rb ~= nil)
local msg = "hello-lua"
assert(lib.rtgcore_ring_buffer_write(rb, msg, #msg) == #msg)
assert(lib.rtgcore_ring_buffer_size(rb) == #msg)
local out = ffi.new("uint8_t[?]", #msg)
assert(lib.rtgcore_ring_buffer_read(rb, out, #msg) == #msg)
assert(ffi.string(out, #msg) == msg)
lib.rtgcore_ring_buffer_destroy(rb)
print("All LuaJIT FFI RTgCore tests passed.")
