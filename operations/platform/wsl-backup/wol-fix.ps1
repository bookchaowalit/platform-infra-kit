# Let the Realtek Ethernet card wake the PC (Windows side). Run as administrator.
$ErrorActionPreference = 'Stop'
$log = "$env:USERPROFILE\wol-fix.log"
Start-Transcript -Path $log -Force | Out-Null
try {
    $nic = Get-NetAdapter -Name Ethernet
    $id  = $nic.PnPDeviceID
    # Same as Device Manager > Power Management: "Allow the computer to turn off
    # this device" (Windows only arms a device for wake when this is on) and
    # "Allow this device to wake the computer".
    $off  = Get-CimInstance -Namespace root/wmi -ClassName MSPower_DeviceEnable     | Where-Object { $_.InstanceName -like "$id*" }
    $wake = Get-CimInstance -Namespace root/wmi -ClassName MSPower_DeviceWakeEnable | Where-Object { $_.InstanceName -like "$id*" }
    "before: turnOff=$($off.Enable) wake=$($wake.Enable)"
    $off  | Set-CimInstance -Property @{ Enable = $true }
    $wake | Set-CimInstance -Property @{ Enable = $true }
    & powercfg.exe /deviceenablewake "$($nic.InterfaceDescription)"
    "deviceenablewake exit: $LASTEXITCODE"
    $off  = Get-CimInstance -Namespace root/wmi -ClassName MSPower_DeviceEnable     | Where-Object { $_.InstanceName -like "$id*" }
    $wake = Get-CimInstance -Namespace root/wmi -ClassName MSPower_DeviceWakeEnable | Where-Object { $_.InstanceName -like "$id*" }
    "after: turnOff=$($off.Enable) wake=$($wake.Enable)"
    "wake armed: " + ((powercfg.exe /devicequery wake_armed) -join '; ')
    "OK"
} catch {
    "ERROR: $_"
} finally {
    Stop-Transcript | Out-Null
}
