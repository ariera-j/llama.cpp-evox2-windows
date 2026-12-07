$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
function Measure-Read([string]$Source, [scriptblock]$Action) {
    $clock = [Diagnostics.Stopwatch]::StartNew()
    try {
        $value = & $Action
        return [ordered]@{source=$Source; status='ok'; elapsed_ms=$clock.ElapsedMilliseconds; value=$value; error=$null}
    } catch {
        return [ordered]@{source=$Source; status='hold'; elapsed_ms=$clock.ElapsedMilliseconds; value=$null; error=$_.Exception.Message; error_id=$_.FullyQualifiedErrorId}
    }
}

$setupSource = 'using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Text;

namespace Evox2Probe2B2 {
    [StructLayout(LayoutKind.Sequential)]
    public struct SP_DEVINFO_DATA {
        public uint cbSize;
        public Guid ClassGuid;
        public uint DevInst;
        public IntPtr Reserved;
    }

    [StructLayout(LayoutKind.Sequential)]
    public struct DEVPROPKEY {
        public Guid fmtid;
        public uint pid;
    }

    public static class SetupApiEnum {
        private const uint DIGCF_PRESENT = 0x00000002;
        private const uint SPDRP_DEVICEDESC = 0x00000000;
        private const uint SPDRP_HARDWAREID = 0x00000001;
        private const uint SPDRP_DRIVER = 0x00000009;
        private const uint SPDRP_LOCATION_INFORMATION = 0x0000000D;
        private const uint SPDRP_BUSNUMBER = 0x00000015;
        private const uint SPDRP_ADDRESS = 0x0000001C;

        [DllImport("setupapi.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        private static extern IntPtr SetupDiGetClassDevsW(ref Guid ClassGuid, IntPtr Enumerator, IntPtr hwndParent, uint Flags);

        [DllImport("setupapi.dll", SetLastError = true)]
        private static extern bool SetupDiEnumDeviceInfo(IntPtr DeviceInfoSet, uint MemberIndex, ref SP_DEVINFO_DATA DeviceInfoData);

        [DllImport("setupapi.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        private static extern bool SetupDiGetDeviceInstanceIdW(IntPtr DeviceInfoSet, ref SP_DEVINFO_DATA DeviceInfoData, StringBuilder DeviceInstanceId, uint DeviceInstanceIdSize, out uint RequiredSize);

        [DllImport("setupapi.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        private static extern bool SetupDiGetDeviceRegistryPropertyW(IntPtr DeviceInfoSet, ref SP_DEVINFO_DATA DeviceInfoData, uint Property, out uint PropertyRegDataType, byte[] PropertyBuffer, uint PropertyBufferSize, out uint RequiredSize);

        [DllImport("setupapi.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        private static extern bool SetupDiGetDevicePropertyW(IntPtr DeviceInfoSet, ref SP_DEVINFO_DATA DeviceInfoData, ref DEVPROPKEY PropertyKey, out uint PropertyType, byte[] PropertyBuffer, uint PropertyBufferSize, out uint RequiredSize, uint Flags);

        [DllImport("setupapi.dll", SetLastError = true)]
        private static extern bool SetupDiDestroyDeviceInfoList(IntPtr DeviceInfoSet);

        private static string GetStrProp(IntPtr hDevInfo, ref SP_DEVINFO_DATA devData, uint prop) {
            uint regType = 0, req = 0;
            byte[] buf = new byte[2048];
            if (!SetupDiGetDeviceRegistryPropertyW(hDevInfo, ref devData, prop, out regType, buf, (uint)buf.Length, out req)) {
                return null;
            }
            if (req == 0) return null;
            int len = (int)Math.Min(req, (uint)buf.Length);
            string s = Encoding.Unicode.GetString(buf, 0, len).TrimEnd(''\0'');
            return s.Replace("\0", "; ");
        }

        private static object GetDwordProp(IntPtr hDevInfo, ref SP_DEVINFO_DATA devData, uint prop) {
            uint regType = 0, req = 0;
            byte[] buf = new byte[4];
            if (!SetupDiGetDeviceRegistryPropertyW(hDevInfo, ref devData, prop, out regType, buf, 4, out req)) {
                return null;
            }
            return BitConverter.ToUInt32(buf, 0);
        }

        private static string GetLocationPaths(IntPtr hDevInfo, ref SP_DEVINFO_DATA devData) {
            var key = new DEVPROPKEY { fmtid = new Guid("a45c254e-df1c-4efd-8020-67d146a850e0"), pid = 37 };
            uint propType = 0, req = 0;
            byte[] buf = new byte[4096];
            if (!SetupDiGetDevicePropertyW(hDevInfo, ref devData, ref key, out propType, buf, (uint)buf.Length, out req, 0)) {
                return null;
            }
            if (req == 0) return null;
            int len = (int)Math.Min(req, (uint)buf.Length);
            string s = Encoding.Unicode.GetString(buf, 0, len).TrimEnd(''\0'');
            return s.Replace("\0", "; ");
        }

        public static List<Dictionary<string, object>> GetPresentDisplayDevices() {
            var list = new List<Dictionary<string, object>>();
            Guid displayGuid = new Guid("4d36e968-e325-11ce-bfc1-08002be10318");
            IntPtr hDevInfo = SetupDiGetClassDevsW(ref displayGuid, IntPtr.Zero, IntPtr.Zero, DIGCF_PRESENT);
            if (hDevInfo == new IntPtr(-1)) throw new Exception("SetupDiGetClassDevsW failed: " + Marshal.GetLastWin32Error());
            try {
                for (uint i = 0; ; i++) {
                    var devData = new SP_DEVINFO_DATA();
                    devData.cbSize = (uint)Marshal.SizeOf(typeof(SP_DEVINFO_DATA));
                    if (!SetupDiEnumDeviceInfo(hDevInfo, i, ref devData)) {
                        int err = Marshal.GetLastWin32Error();
                        if (err == 259) break;
                        throw new Exception("SetupDiEnumDeviceInfo failed: " + err);
                    }
                    var sb = new StringBuilder(512);
                    uint req = 0;
                    string instId = SetupDiGetDeviceInstanceIdW(hDevInfo, ref devData, sb, (uint)sb.Capacity, out req) ? sb.ToString() : null;
                    list.Add(new Dictionary<string, object> {
                        { "index", i },
                        { "instance_id", instId },
                        { "description", GetStrProp(hDevInfo, ref devData, SPDRP_DEVICEDESC) },
                        { "hardware_id", GetStrProp(hDevInfo, ref devData, SPDRP_HARDWAREID) },
                        { "location", GetStrProp(hDevInfo, ref devData, SPDRP_LOCATION_INFORMATION) },
                        { "location_paths", GetLocationPaths(hDevInfo, ref devData) },
                        { "driver_key", GetStrProp(hDevInfo, ref devData, SPDRP_DRIVER) },
                        { "bus_number", GetDwordProp(hDevInfo, ref devData, SPDRP_BUSNUMBER) },
                        { "address", GetDwordProp(hDevInfo, ref devData, SPDRP_ADDRESS) }
                    });
                }
            } finally {
                SetupDiDestroyDeviceInfoList(hDevInfo);
            }
            return list;
        }
    }
}
'
    $video = Measure-Read 'Control\Video\*\0000' {
        $rows = @(Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\Video\*\0000' -ErrorAction Stop |
            Where-Object { $_.DriverDesc -match 'Radeon.*8060S' } |
            Select-Object PSPath,DriverDesc,DriverVersion,DriverDate,ReleaseVersion,MatchingDeviceId,'HardwareInformation.qwMemorySize')
        return ,$rows
    }
    $setup = Measure-Read 'HIP-I3 SetupAPI DIGCF_PRESENT' {
        if (-not ('Evox2Probe2B2.SetupApiEnum' -as [type])) { Add-Type -TypeDefinition $SetupSource }
        return ,@([Evox2Probe2B2.SetupApiEnum]::GetPresentDisplayDevices())
    }
    $driver = Measure-Read 'Present AMD PCI instance and exact SetupAPI SPDRP_DRIVER key' {
        if ($setup.status -ne 'ok' -or $video.status -ne 'ok') { throw 'SetupAPI or Control Video read failed' }
        $devices = @($setup.value | Where-Object {
            $_.instance_id -match '^PCI\\VEN_1002&' -and $_.description -match 'Radeon.*8060S'
        })
        if ($devices.Count -ne 1) { throw "Present Radeon 8060S matches=$($devices.Count)" }
        if (@($video.value).Count -ne 1) { throw "Control Video Radeon 8060S matches=$(@($video.value).Count)" }
        $device = $devices[0]
        $registered = @($video.value)[0]
        if ($device.driver_key -notmatch '^\{4d36e968-e325-11ce-bfc1-08002be10318\}\\[0-9]{4}$') { throw 'Missing or unexpected SetupAPI driver key' }
        $key = 'HKLM:\SYSTEM\CurrentControlSet\Control\Class\' + $device.driver_key
        $read = Get-ItemProperty -LiteralPath $key -ErrorAction Stop
        $matching = [string]$read.MatchingDeviceId
        if ($matching -notmatch '^PCI\\VEN_1002&DEV_[0-9A-F]{4}' -or
            -not $device.instance_id.StartsWith(($matching -replace '&REV_[0-9A-F]{2}$',''), [StringComparison]::OrdinalIgnoreCase)) {
            throw 'Present PCI instance and class MatchingDeviceId differ'
        }
        if ($read.DriverDesc -notmatch 'Radeon.*8060S' -or $read.DriverVersion -cne '32.0.32029.2010' -or
            [string]::IsNullOrWhiteSpace($read.DriverDate) -or
            $registered.DriverVersion -cne $read.DriverVersion -or
            $registered.DriverDate -cne $read.DriverDate -or $registered.MatchingDeviceId -ine $matching) {
            throw 'Radeon driver fields missing or Control Video does not agree with active class key'
        }
        $memory = $read.'HardwareInformation.qwMemorySize'
        if ($null -eq $memory -or [long]$memory -ne 96GB) { throw 'Active driver UMA is missing or differs from 96 GiB' }
        return [ordered]@{instance=$device.instance_id; key=$key; description=$read.DriverDesc; version=$read.DriverVersion;
            date=$read.DriverDate; release=$read.ReleaseVersion; matching_id=$matching; uma_bytes=[long]$memory;
            video_reported_uma=$registered.'HardwareInformation.qwMemorySize'}
    }

return [ordered]@{video=$video; setupapi=$setup; driver=$driver}
