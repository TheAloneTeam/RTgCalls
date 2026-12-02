using Libdl

const LIB_PATH = normpath(joinpath(@__DIR__, "..", "..", "native", "build", "librtgcore." * Libdl.dlext))
const LIB = Libdl.dlopen(LIB_PATH)

ver_ptr = ccall(Libdl.dlsym(LIB, :rtgcore_version), Cstring, ())
@assert unsafe_string(ver_ptr) == "0.1.0"

abi = ccall(Libdl.dlsym(LIB, :rtgcore_abi_version), UInt32, ())
@assert abi == 1

null_rb = ccall(Libdl.dlsym(LIB, :rtgcore_ring_buffer_create), Ptr{Cvoid}, (Csize_t,), 0)
@assert null_rb == C_NULL

rb = ccall(Libdl.dlsym(LIB, :rtgcore_ring_buffer_create), Ptr{Cvoid}, (Csize_t,), 32)
@assert rb != C_NULL

msg = Vector{UInt8}("hello-julia")
written = ccall(Libdl.dlsym(LIB, :rtgcore_ring_buffer_write), Csize_t, (Ptr{Cvoid}, Ptr{UInt8}, Csize_t), rb, msg, length(msg))
@assert written == length(msg)

sz = ccall(Libdl.dlsym(LIB, :rtgcore_ring_buffer_size), Csize_t, (Ptr{Cvoid},), rb)
@assert sz == length(msg)

out = Vector{UInt8}(undef, length(msg))
read_n = ccall(Libdl.dlsym(LIB, :rtgcore_ring_buffer_read), Csize_t, (Ptr{Cvoid}, Ptr{UInt8}, Csize_t), rb, out, length(out))
@assert read_n == length(msg)
@assert String(out) == "hello-julia"

ccall(Libdl.dlsym(LIB, :rtgcore_ring_buffer_destroy), Cvoid, (Ptr{Cvoid},), rb)

pcm_in = Int16[1000, -1000]
pcm_out = zeros(Int16, 2)
ccall(Libdl.dlsym(LIB, :rtgcore_scale_pcm16_volume), Cvoid, (Ptr{Int16}, Ptr{Int16}, Csize_t, Cint), pcm_in, pcm_out, 2, 50)
@assert pcm_out == Int16[500, -500]

rms = ccall(Libdl.dlsym(LIB, :rtgcore_compute_rms_level), Cdouble, (Ptr{Int16}, Csize_t), pcm_in, 2)
@assert rms > 0.0

Libdl.dlclose(LIB)
println("All Julia FFI RTgCore tests passed.")
