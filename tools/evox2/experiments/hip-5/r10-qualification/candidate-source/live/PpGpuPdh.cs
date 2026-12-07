using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;

public sealed class PpGpuPdh : IDisposable
{
    const uint MoreData = 0x800007d2;
    const uint LargeRawCount = 0x00010100;
    const uint RawCount = 0x00010000;
    const uint FormatLarge = 0x400;
    const int Capacity = 16384;
    const string Prefix = @"\GPU Adapter Memory";
    readonly IntPtr[] counters = new IntPtr[2];
    readonly string[] metrics = { "Dedicated Usage", "Shared Usage" };
    IntPtr query;
    IntPtr buffer;

    [StructLayout(LayoutKind.Explicit, Size = 16)]
    struct Value {
        [FieldOffset(0)] public uint Status;
        [FieldOffset(8)] public long Bytes;
    }

    [StructLayout(LayoutKind.Sequential)]
    struct Item {
        public IntPtr Name;
        public Value Value;
    }

    public sealed class Counter {
        public string path;
        public uint status;
        public long value;
        public string utc;
        public uint counter_type;
    }

    [DllImport("pdh.dll", CharSet = CharSet.Unicode, ExactSpelling = true)]
    static extern uint PdhOpenQueryW(string source, IntPtr data, out IntPtr handle);
    [DllImport("pdh.dll", CharSet = CharSet.Unicode, ExactSpelling = true)]
    static extern uint PdhAddEnglishCounterW(IntPtr query, string path, IntPtr data, out IntPtr counter);
    [DllImport("pdh.dll", CharSet = CharSet.Unicode, ExactSpelling = true)]
    static extern uint PdhGetCounterInfoW(IntPtr counter, [MarshalAs(UnmanagedType.Bool)] bool explain, ref uint bytes, IntPtr buffer);
    [DllImport("pdh.dll", ExactSpelling = true)]
    static extern uint PdhCollectQueryDataWithTime(IntPtr query, out long utcFileTime);
    [DllImport("pdh.dll", CharSet = CharSet.Unicode, ExactSpelling = true)]
    static extern uint PdhGetFormattedCounterArrayW(IntPtr counter, uint format, ref uint bytes, out uint count, IntPtr buffer);
    [DllImport("pdh.dll", ExactSpelling = true)]
    static extern uint PdhCloseQuery(IntPtr query);

    static void Check(uint code, string operation)
    {
        if (code != 0) throw new InvalidOperationException(operation + ": 0x" + code.ToString("x8"));
    }

    public PpGpuPdh()
    {
        if (IntPtr.Size != 8) throw new InvalidOperationException("PDH reader requires x64");
        try {
            buffer = Marshal.AllocHGlobal(Capacity);
            Check(PdhOpenQueryW(null, IntPtr.Zero, out query), "PdhOpenQuery");
            for (int i = 0; i < metrics.Length; ++i) {
                string path = Prefix + @"(*)\" + metrics[i];
                Check(PdhAddEnglishCounterW(query, path, IntPtr.Zero, out counters[i]), "PdhAddEnglishCounter");
            }
        } catch {
            Dispose();
            throw;
        }
    }

    public Counter[] Read()
    {
        long filetime;
        Check(PdhCollectQueryDataWithTime(query, out filetime), "PdhCollectQueryDataWithTime");
        // Live PDH returned local wall-clock FILETIME on EVO-X2.
        var wall = DateTime.SpecifyKind(DateTime.FromFileTimeUtc(filetime), DateTimeKind.Unspecified);
        var zone = TimeZoneInfo.Local;
        if (zone.IsAmbiguousTime(wall) || zone.IsInvalidTime(wall))
            throw new InvalidOperationException("PDH timestamp is ambiguous or invalid in the local time zone");
        var stamp = TimeZoneInfo.ConvertTimeToUtc(wall, zone).ToString("o");
        var rows = new List<Counter>(16);
        int size = Marshal.SizeOf(typeof(Item));
        for (int i = 0; i < counters.Length; ++i) {
            uint bytes = Capacity;
            // PDH_COUNTER_INFO starts with dwLength and dwType.
            Check(PdhGetCounterInfoW(counters[i], false, ref bytes, buffer), "PdhGetCounterInfo");
            uint type = unchecked((uint)Marshal.ReadInt32(buffer, 4));
            if (type != LargeRawCount && type != RawCount)
                throw new InvalidOperationException("Expected single-sample raw count, type 0x" + type.ToString("x8"));
            bytes = Capacity;
            uint count;
            uint result = PdhGetFormattedCounterArrayW(counters[i], FormatLarge, ref bytes, out count, buffer);
            if (result == MoreData) throw new InvalidOperationException("PDH array exceeds fixed buffer");
            Check(result, "PdhGetFormattedCounterArray");
            if (count == 0 || count > 64 || count * size > bytes || bytes > Capacity)
                throw new InvalidOperationException("Missing or oversize GPU counter array");
            var names = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            long start = buffer.ToInt64();
            for (int j = 0; j < count; ++j) {
                var item = (Item)Marshal.PtrToStructure(IntPtr.Add(buffer, j * size), typeof(Item));
                long offset = item.Name.ToInt64() - start;
                if (offset < count * size || offset >= bytes || (offset & 1) != 0)
                    throw new InvalidOperationException("PDH name pointer out of range");
                int length = 0;
                while (offset + 2 * length + 1 < bytes && length < 256 &&
                       Marshal.ReadInt16(item.Name, length * 2) != 0) ++length;
                if (length == 0 || length == 256 || offset + 2 * length + 1 >= bytes)
                    throw new InvalidOperationException("Invalid PDH name length");
                string name = Marshal.PtrToStringUni(item.Name, length);
                if (!names.Add(name) || name.IndexOf('#') >= 0 || item.Value.Status > 1 || item.Value.Bytes < 0)
                    throw new InvalidOperationException("Ambiguous or invalid GPU counter");
                rows.Add(new Counter { path = Prefix + "(" + name + @")\" + metrics[i],
                    status = item.Value.Status, value = item.Value.Bytes, utc = stamp, counter_type = type });
            }
        }
        return rows.ToArray();
    }

    public void Dispose()
    {
        try {
            if (query != IntPtr.Zero) {
                IntPtr handle = query;
                query = IntPtr.Zero;
                Check(PdhCloseQuery(handle), "PdhCloseQuery");
            }
        } finally {
            if (buffer != IntPtr.Zero) {
                Marshal.FreeHGlobal(buffer);
                buffer = IntPtr.Zero;
            }
        }
    }
}
