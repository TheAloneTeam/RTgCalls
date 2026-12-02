# frozen_string_literal: true

require "fiddle"
require "fiddle/import"

module RTgCore
  extend Fiddle::Importer
  dlload File.expand_path("../../native/build/librtgcore.so", __dir__)

  extern "const char* rtgcore_version()"
  extern "unsigned int rtgcore_abi_version()"
  extern "void* rtgcore_ring_buffer_create(size_t)"
  extern "void rtgcore_ring_buffer_destroy(void*)"
  extern "size_t rtgcore_ring_buffer_write(void*, const unsigned char*, size_t)"
  extern "size_t rtgcore_ring_buffer_read(void*, unsigned char*, size_t)"
  extern "size_t rtgcore_ring_buffer_size(void*)"
end

raise "Version mismatch" unless RTgCore.rtgcore_version.to_s == "0.1.0"
raise "ABI mismatch" unless RTgCore.rtgcore_abi_version == 1

rb = RTgCore.rtgcore_ring_buffer_create(32)
raise "Allocation failed" if rb.null?

msg = "hello-ruby"
raise "Write failed" unless RTgCore.rtgcore_ring_buffer_write(rb, msg, msg.bytesize) == msg.bytesize
raise "Size failed" unless RTgCore.rtgcore_ring_buffer_size(rb) == msg.bytesize

out = +" " * msg.bytesize
n = RTgCore.rtgcore_ring_buffer_read(rb, out, msg.bytesize)
raise "Read failed" unless out.byteslice(0, n) == msg

RTgCore.rtgcore_ring_buffer_destroy(rb)
puts "All Ruby Fiddle RTgCore tests passed."
