using System.Runtime.InteropServices;
using System.Text;

namespace RTgCalls;

internal static class Native
{
    private const string Lib = "rtgcore";

    [DllImport(Lib, CallingConvention = CallingConvention.Cdecl)]
    public static extern IntPtr rtgcore_version();

    [DllImport(Lib, CallingConvention = CallingConvention.Cdecl)]
    public static extern uint rtgcore_abi_version();

    [DllImport(Lib, CallingConvention = CallingConvention.Cdecl)]
    public static extern IntPtr rtgcore_ring_buffer_create(nuint capacity);

    [DllImport(Lib, CallingConvention = CallingConvention.Cdecl)]
    public static extern void rtgcore_ring_buffer_destroy(IntPtr rb);

    [DllImport(Lib, CallingConvention = CallingConvention.Cdecl)]
    public static extern nuint rtgcore_ring_buffer_write(IntPtr rb, byte[] data, nuint len);

    [DllImport(Lib, CallingConvention = CallingConvention.Cdecl)]
    public static extern nuint rtgcore_ring_buffer_read(IntPtr rb, byte[] outBuf, nuint len);

    [DllImport(Lib, CallingConvention = CallingConvention.Cdecl)]
    public static extern nuint rtgcore_ring_buffer_size(IntPtr rb);

    [DllImport(Lib, CallingConvention = CallingConvention.Cdecl)]
    public static extern void rtgcore_scale_pcm16_volume(short[] input, short[] output, nuint sampleCount, int volumePercent);

    [DllImport(Lib, CallingConvention = CallingConvention.Cdecl)]
    public static extern double rtgcore_compute_rms_level(short[] input, nuint sampleCount);
}

public sealed class RingBuffer : IDisposable
{
    private IntPtr _handle;

    public RingBuffer(int capacity)
    {
        if (capacity <= 0) throw new ArgumentOutOfRangeException(nameof(capacity));
        _handle = Native.rtgcore_ring_buffer_create((nuint)capacity);
        if (_handle == IntPtr.Zero) throw new OutOfMemoryException();
    }

    public int Write(byte[] data) => (int)Native.rtgcore_ring_buffer_write(_handle, data, (nuint)data.Length);

    public byte[] Read(int maxLen)
    {
        var buf = new byte[maxLen];
        int n = (int)Native.rtgcore_ring_buffer_read(_handle, buf, (nuint)maxLen);
        return buf[..n];
    }

    public int Size => (int)Native.rtgcore_ring_buffer_size(_handle);

    public void Dispose()
    {
        if (_handle != IntPtr.Zero)
        {
            Native.rtgcore_ring_buffer_destroy(_handle);
            _handle = IntPtr.Zero;
        }
    }
}

public static class Program
{
    public static void Main()
    {
        string ver = Marshal.PtrToStringAnsi(Native.rtgcore_version()) ?? "";
        if (string.IsNullOrEmpty(ver) || Native.rtgcore_abi_version() != 1)
            throw new Exception($"Unexpected version {ver}");

        using var rb = new RingBuffer(32);
        byte[] msg = Encoding.UTF8.GetBytes("hello-csharp");
        if (rb.Write(msg) != msg.Length || rb.Size != msg.Length)
            throw new Exception("Write/Size failed");
        if (Encoding.UTF8.GetString(rb.Read(msg.Length)) != "hello-csharp")
            throw new Exception("Read failed");

        short[] pcm = [1000, -1000];
        var scaled = new short[2];
        Native.rtgcore_scale_pcm16_volume(pcm, scaled, 2, 50);
        if (scaled[0] != 500 || scaled[1] != -500)
            throw new Exception("Volume scale failed");
        if (Native.rtgcore_compute_rms_level(pcm, 2) <= 0.0)
            throw new Exception("RMS failed");

        Console.WriteLine("All C# P/Invoke RTgCore tests passed.");
    }
}
