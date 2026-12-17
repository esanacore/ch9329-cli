<#
.SYNOPSIS
    List the CH9329 board's USB devices and any serial ports on this computer.
.DESCRIPTION
    Read-only. Looks closely at anything with WCH's vendor ID (1A86): hardware
    IDs, and the manufacturer and product strings the device itself reports.

    The default output is safe to publish: serial numbers are hidden and other
    devices are left out. -Full shows everything, so keep that output in private/.
.EXAMPLE
    ./scripts/enumerate-usb.ps1 | Out-File docs/enumeration.txt -Encoding utf8
.EXAMPLE
    ./scripts/enumerate-usb.ps1 -Full | Out-File private/enumeration-full.txt -Encoding utf8
#>
param([string]$VendorId = '1A86', [switch]$Full)

Add-Type -Namespace Probe -Name Hid -MemberDefinition @'
[DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
static extern Microsoft.Win32.SafeHandles.SafeFileHandle CreateFileW(
    string path, uint access, uint share, IntPtr security, uint mode, uint flags, IntPtr template);
[DllImport("hid.dll")]
static extern bool HidD_GetManufacturerString(Microsoft.Win32.SafeHandles.SafeFileHandle h, byte[] buffer, int size);
[DllImport("hid.dll")]
static extern bool HidD_GetProductString(Microsoft.Win32.SafeHandles.SafeFileHandle h, byte[] buffer, int size);

// Access 0 asks for metadata only, which works even for keyboards and mice
// that Windows holds open. Share 3 is read + write, mode 3 is "open existing".
public static string[] Strings(string path) {
    using (var h = CreateFileW(path, 0, 3, IntPtr.Zero, 3, 0, IntPtr.Zero)) {
        if (h.IsInvalid) return new[] { "(could not open)", "(could not open)" };
        var maker = new byte[254]; var product = new byte[254];
        bool gotMaker = HidD_GetManufacturerString(h, maker, maker.Length);
        bool gotProduct = HidD_GetProductString(h, product, product.Length);
        return new[] { gotMaker ? Text(maker) : "(none)", gotProduct ? Text(product) : "(none)" };
    }
}
static string Text(byte[] b) { return System.Text.Encoding.Unicode.GetString(b).Split('\0')[0]; }
'@

$hidInterface = '{4d1e55b2-f16f-11cf-88cb-001111000030}'
$present = Get-PnpDevice -PresentOnly
$wide = @{ Width = 220 }

# The last part of an instance ID is a serial number or is specific to this
# computer. FTDI also puts the serial after the product ID.
function Format-InstanceId([string]$Id) {
    if ($Full) { return $Id }
    $Id -replace '\\[^\\]+$', '\(hidden)' -replace '(\+PID_[0-9A-F]{4})\+[^\\]+', '$1+(hidden)'
}

"Captured: $(Get-Date -Format 'yyyy-MM-dd')"
''
"== Devices with VID_$VendorId =="
$matching = @($present | Where-Object InstanceId -Match "VID_$VendorId" | Sort-Object InstanceId)
if (-not $matching) { "None present." }
foreach ($device in $matching) {
    $properties = @{}
    Get-PnpDeviceProperty -InstanceId $device.InstanceId | ForEach-Object { $properties[$_.KeyName] = $_.Data }
    ''
    "Instance ID:        $(Format-InstanceId $device.InstanceId)"
    "Name / class:       $($device.FriendlyName) / $($device.Class) ($($device.Status))"
    "Hardware IDs:       $($properties['DEVPKEY_Device_HardwareIds'] -join '; ')"
    "Driver maker:       $($properties['DEVPKEY_Device_Manufacturer'])"
    "USB product string: $($properties['DEVPKEY_Device_BusReportedDeviceDesc'])"
    if ($device.InstanceId -like 'HID\*') {
        $path = '\\?\' + $device.InstanceId.Replace('\', '#') + '#' + $hidInterface
        $maker, $product = [Probe.Hid]::Strings($path)
        "HID manufacturer:   $maker"
        "HID product:        $product"
    }
}

''
'== Serial ports =='
$ports = @($present | Where-Object Class -EQ 'Ports' | Sort-Object InstanceId)
$idColumn = @{ Name = 'InstanceId'; Expression = { Format-InstanceId $_.InstanceId } }
if ($ports) { $ports | Format-Table -AutoSize Status, FriendlyName, Manufacturer, $idColumn | Out-String @wide }
else { 'None present.' }

if (-not $Full) { return }
''
'== All present USB and HID devices =='
$present | Where-Object InstanceId -Match '^(USB|HID)\\' | Sort-Object InstanceId |
    Format-Table -AutoSize Status, Class, FriendlyName, InstanceId | Out-String @wide
