# Remote Windows VMware hosts

Use this when the VMs run on another machine, usually a Windows PC with VMware Workstation that you reach over SSH or a remote-exec tool. The machine you work from often has no VMware at all, so `vmctl doctor` reports `vmrun: NOT FOUND` there. Either run vmctl on the host (Git Bash works: clone the skill there and run `doctor`), or drive `vmrun.exe` remotely using the rules below.

## Remote execution

- The default shell of Windows OpenSSH is PowerShell. Quotes, pipes, `&&` and `$` are parsed by PowerShell first, so put anything longer than one command into a `.ps1` file and run it with `powershell -NoProfile -ExecutionPolicy Bypass -File <path>`.
- Call native executables with the call operator and quoted paths: `& 'C:\...\vmrun.exe' list`. Check `$LASTEXITCODE` after each call.
- Retry each remote step on failure. A dropped Wi-Fi or VPN link is not evidence that the VM failed.
- Convert text sources to CRLF before copying them to a Windows host that compiles them. LF sources can be misread under GBK code pages.
- Delete remote temporary files (screenshots, scripts, secret files) as soon as they are copied back.

## Secrets

- Keep guest and VM passwords in the operator's password store (macOS: `security find-generic-password -s <service> -w`). Never put them in shell history, repository files or screenshots.
- Pipe a secret into a remote PowerShell over stdin, then read it in the script: `printf '%s\n' "$pw" | ssh <host> "powershell -NoProfile -File C:\\tmp\\run.ps1"`, with `$p = [Console]::In.ReadLine()` inside `run.ps1`. Do not echo `$p`.
- Remote-exec tools that do not forward stdin (for example, a tool whose `exec` takes the command as text): upload the secret as a `0600` file into a private temp folder, have the script read it (`Get-Content -First 1`) and delete it straight away, then delete the script too.
- `vmrun` takes `-vp` and `-gp` values on its command line. They are visible to other local processes while vmrun runs, so use them only on a host you control, and mask them in captured output: `ForEach-Object { $_ -replace [regex]::Escape($p), '****' }`.

## Start VMs detached

- Processes started by an SSH or remote-exec session are killed when that session ends. A VM started with `vmrun start` from such a session dies with it; the guest log shows an abrupt `recv detected remote shutdown`.
- Start VMs through WMI, which keeps the process outside the session:

  ```powershell
  Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{ CommandLine = '"C:\...\vmrun.exe" start "D:\VMs\<name>\<name>.vmx" nogui' }
  ```

  Confirm with `Get-Process vmware-vmx`. `vmrun list` does not always show VMs started this way.
- Short commands (`stop`, `captureScreen`, file copies) are fine over SSH. Long orchestration should also run detached through WMI, logging progress to a file you poll. Do not pipe a detached job's output into `| tail`: the open pipe keeps the SSH session attached.
- A VM opened from the logged-on desktop may be unreachable from an SSH session. Then run the vmrun call through a scheduled task that runs only while a user is logged on.

## Encrypted VMs

- Every vmrun call against an encrypted VM needs `-vp <password>`. `captureScreen` with `-vp` worked (observed).
- `snapshot` and `deleteSnapshot` on a running encrypted VM can fail with an encrypted-VM authentication error (`加密的虚拟机身份验证失败` on Chinese-locale hosts). Power the guest off first. `revertToSnapshot` and `start` were unaffected (observed).
- `typeKeystrokesInGuest` was refused with a host-permission error (`主机权限不足`) on an encrypted VM (observed). See `screenshots-and-input.md` for other input routes.

## Snapshots and disk

- A snapshot of a running VM includes memory: about 4 GB and 5–6 minutes for a 4 GB guest, plus delta disks (observed). Check free space on the host before taking one: `Get-PSDrive -PSProvider FileSystem`.
- Name temporary snapshots with a prefix (`tmp-<task>-<date>`), delete each one when its use ends, and note when you created and deleted it. Never delete the baseline snapshot (commonly `init`) without the owner's say-so.
- `deleteSnapshot` on a powered-off VM can drop the snapshot record but leave the delta disks in place, so no space comes back (observed). Reclaim it with "Clean Up Disk" in Workstation while the VM is off.

## Clocks, addresses and shared VMs

- Linux guests without NTP drift after the host sleeps. Compare `date` with the host before time-sensitive tests, and correct it with `sudo hwclock --hctosys` (see `linux-guest.md`).
- Guest IP addresses change when DHCP leases renew. Query them before each connection: `vmctl ip <vm>` or `vmrun getGuestIPAddress <vmx>`.
- Before you change a VM that other people or agents may use, check recent logins and package logs (`last`, `/var/log/dpkg.log`). If it is in use, ask first.
