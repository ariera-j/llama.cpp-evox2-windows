Add-Type -TypeDefinition @'
using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Text;

namespace Evox2Probe2B2 {
    [StructLayout(LayoutKind.Sequential)]
    public struct LUID {
        public uint LowPart;
        public int HighPart;
    }

    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    public struct DXGI_ADAPTER_DESC1 {
        [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 128)]
        public string Description;
        public uint VendorId;
        public uint DeviceId;
        public uint SubSysId;
        public uint Revision;
        public UIntPtr DedicatedVideoMemory;
        public UIntPtr DedicatedSystemMemory;
        public UIntPtr SharedSystemMemory;
        public LUID AdapterLuid;
        public uint Flags;
    }

    [ComImport, Guid("770aae78-f26f-4dba-a829-253c83d1b387"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    public interface IDXGIFactory1 {
        [PreserveSig] int SetPrivateData(ref Guid Name, uint DataSize, IntPtr pData);
        [PreserveSig] int SetPrivateDataInterface(ref Guid Name, IntPtr pUnknown);
        [PreserveSig] int GetPrivateData(ref Guid Name, ref uint pDataSize, IntPtr pData);
        [PreserveSig] int GetParent(ref Guid riid, out IntPtr ppParent);
        [PreserveSig] int EnumAdapters(uint Adapter, out IntPtr ppAdapter);
        [PreserveSig] int MakeWindowAssociation(IntPtr WindowHandle, uint Flags);
        [PreserveSig] int GetWindowAssociation(out IntPtr pWindowHandle);
        [PreserveSig] int CreateSwapChain(IntPtr pDevice, IntPtr pDesc, out IntPtr ppSwapChain);
        [PreserveSig] int CreateSoftwareAdapter(IntPtr Module, out IntPtr ppAdapter);
        [PreserveSig] int EnumAdapters1(uint Adapter, out IntPtr ppAdapter);
        [PreserveSig] bool IsCurrent();
    }

    [ComImport, Guid("29038f61-3839-4626-91fd-086879011a05"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    public interface IDXGIAdapter1 {
        [PreserveSig] int SetPrivateData(ref Guid Name, uint DataSize, IntPtr pData);
        [PreserveSig] int SetPrivateDataInterface(ref Guid Name, IntPtr pUnknown);
        [PreserveSig] int GetPrivateData(ref Guid Name, ref uint pDataSize, IntPtr pData);
        [PreserveSig] int GetParent(ref Guid riid, out IntPtr ppParent);
        [PreserveSig] int EnumOutputs(uint Output, out IntPtr ppOutput);
        [PreserveSig] int GetDesc(IntPtr pDesc);
        [PreserveSig] int CheckInterfaceSupport(ref Guid InterfaceName, out long pUMDVersion);
        [PreserveSig] int GetDesc1(out DXGI_ADAPTER_DESC1 pDesc);
    }

    public static class DxgiEnum {
        [DllImport("dxgi.dll")]
        private static extern int CreateDXGIFactory1(ref Guid riid, out IDXGIFactory1 ppFactory);

        public static List<Dictionary<string, object>> GetAdapters() {
            var list = new List<Dictionary<string, object>>();
            Guid iid = new Guid("770aae78-f26f-4dba-a829-253c83d1b387");
            IDXGIFactory1 factory;
            int hr = CreateDXGIFactory1(ref iid, out factory);
            if (hr != 0) throw new Exception("CreateDXGIFactory1 failed: 0x" + hr.ToString("x8"));
            try {
                for (uint i = 0; ; i++) {
                    IntPtr pAdapter;
                    int ehr = factory.EnumAdapters1(i, out pAdapter);
                    if (ehr == unchecked((int)0x887A0002)) break;
                    if (ehr != 0) throw new Exception("EnumAdapters1 failed: 0x" + ehr.ToString("x8"));
                    try {
                        var adapter = (IDXGIAdapter1)Marshal.GetObjectForIUnknown(pAdapter);
                        DXGI_ADAPTER_DESC1 desc;
                        int dhr = adapter.GetDesc1(out desc);
                        if (dhr != 0) throw new Exception("GetDesc1 failed: 0x" + dhr.ToString("x8"));
                        uint hiU = unchecked((uint)desc.AdapterLuid.HighPart);
                        string luidStr = string.Format("luid_0x{0:x8}_0x{1:x8}", hiU, desc.AdapterLuid.LowPart);
                        list.Add(new Dictionary<string, object> {
                            { "index", i },
                            { "description", desc.Description },
                            { "vendor_id", desc.VendorId },
                            { "device_id", desc.DeviceId },
                            { "subsys_id", desc.SubSysId },
                            { "revision", desc.Revision },
                            { "dedicated_vram_bytes", desc.DedicatedVideoMemory.ToUInt64() },
                            { "dedicated_sys_bytes", desc.DedicatedSystemMemory.ToUInt64() },
                            { "shared_sys_bytes", desc.SharedSystemMemory.ToUInt64() },
                            { "luid_high", desc.AdapterLuid.HighPart },
                            { "luid_low", desc.AdapterLuid.LowPart },
                            { "luid_str", luidStr },
                            { "flags", desc.Flags }
                        });
                    } finally {
                        Marshal.Release(pAdapter);
                    }
                }
            } finally {
                Marshal.ReleaseComObject(factory);
            }
            return list;
        }
}
}
'@
[Evox2Probe2B2.DxgiEnum]::GetAdapters()
