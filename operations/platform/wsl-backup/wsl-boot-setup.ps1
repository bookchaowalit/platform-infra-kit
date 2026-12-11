# Make WSL (Ubuntu) and Tailscale come up at boot, with nobody signed in to Windows.
# Run elevated. No password is stored: the task uses S4U ("Do not store password").
$ErrorActionPreference = 'Stop'
$log = "$env:USERPROFILE\wsl-boot-setup.log"
Start-Transcript -Path $log -Force | Out-Null
try {
    # 1. Tailscale on Windows keeps running without a signed-in user.
    & "C:\Program Files\Tailscale\tailscale.exe" set --unattended
    "tailscale set --unattended: exit $LASTEXITCODE"

    # 2. Task that starts WSL at boot and keeps it running.
    $name   = 'WSL Boot (Ubuntu)'
    $user   = "$env:COMPUTERNAME\bookchaowalit"
    $action = New-ScheduledTaskAction -Execute 'C:\WINDOWS\System32\conhost.exe' `
        -Argument '--headless C:\WINDOWS\System32\wsl.exe -d Ubuntu --exec /bin/sleep infinity'
    $trigger = New-ScheduledTaskTrigger -AtStartup
    $trigger.Delay = 'PT30S'
    $principal = New-ScheduledTaskPrincipal -UserId $user -LogonType S4U -RunLevel Limited
    $settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) `
        -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) `
        -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -MultipleInstances IgnoreNew
    Register-ScheduledTask -TaskName $name -Action $action -Trigger $trigger -Principal $principal `
        -Settings $settings -Description 'Starts WSL Ubuntu at boot without sign-in (sshd, tailscaled run under systemd). Set up by Claude.' -Force | Out-Null
    $t = Get-ScheduledTask -TaskName $name
    "task: $($t.TaskName) state=$($t.State) logon=$($t.Principal.LogonType)"
    "OK"
} catch {
    "ERROR: $_"
} finally {
    Stop-Transcript | Out-Null
}
