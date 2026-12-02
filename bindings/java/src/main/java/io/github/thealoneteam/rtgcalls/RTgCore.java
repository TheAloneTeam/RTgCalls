package io.github.thealoneteam.rtgcalls;

public final class RTgCore implements AutoCloseable {
    static {
        System.loadLibrary("rtgcore_jni");
    }

    private long handle;

    public static native String version();
    public static native int abiVersion();
    private static native long ringBufferCreate(int capacity);
    private static native void ringBufferDestroy(long handle);
    private static native int ringBufferWrite(long handle, byte[] data);
    private static native byte[] ringBufferRead(long handle, int maxLen);
    private static native int ringBufferSize(long handle);
    public static native short[] scalePcm16Volume(short[] input, int volumePercent);
    public static native double computeRmsLevel(short[] input);

    public RTgCore(int capacity) {
        if (capacity <= 0) {
            throw new IllegalArgumentException("capacity must be > 0");
        }
        this.handle = ringBufferCreate(capacity);
        if (this.handle == 0) {
            throw new OutOfMemoryError("Failed to allocate RingBuffer");
        }
    }

    public int write(byte[] data) {
        ensureOpen();
        return ringBufferWrite(handle, data);
    }

    public byte[] read(int maxLen) {
        ensureOpen();
        return ringBufferRead(handle, maxLen);
    }

    public int size() {
        ensureOpen();
        return ringBufferSize(handle);
    }

    private void ensureOpen() {
        if (handle == 0) {
            throw new IllegalStateException("RTgCore RingBuffer already closed");
        }
    }

    @Override
    public void close() {
        if (handle != 0) {
            ringBufferDestroy(handle);
            handle = 0;
        }
    }

    public static void main(String[] args) {
        if (version() == null || version().isEmpty() || abiVersion() != 1) {
            throw new AssertionError("Unexpected version/ABI");
        }
        try (RTgCore rb = new RTgCore(32)) {
            byte[] msg = "hello-java".getBytes();
            if (rb.write(msg) != msg.length || rb.size() != msg.length) {
                throw new AssertionError("Write/size mismatch");
            }
            if (!"hello-java".equals(new String(rb.read(msg.length)))) {
                throw new AssertionError("Read mismatch");
            }
        }
        short[] scaled = scalePcm16Volume(new short[]{1000, -1000}, 50);
        if (scaled[0] != 500 || scaled[1] != -500) {
            throw new AssertionError("Volume scale mismatch");
        }
        if (computeRmsLevel(new short[]{1000, -1000}) <= 0.0) {
            throw new AssertionError("RMS mismatch");
        }
        System.out.println("All Java/JNI RTgCore tests passed.");
    }
}
