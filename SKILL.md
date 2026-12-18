---
name: vmctl
description: Control VMware Workstation/Fusion VMs via vmrun — power on/off, suspend, reset, guest IP, snapshots, bash inside Linux guests (exec), guest network diagnosis & repair (netcheck, --fix-dhcp), and VM console screenshots (screenshot). Use when the user wants to start/stop a VM (虚拟机开关机), capture or inspect a VM's screen (VM 截图、看界面、greeter/锁屏/桌面), manage snapshots, run commands in a Linux guest (Ubuntu/Kylin/UOS), type into a VM console or use its VNC console, troubleshoot guest networking (虚拟机网络不通), or work with VMs on a remote Windows VMware host. Windows (Git Bash)、WSL、Linux、macOS(Fusion) 通用。
---

# vmctl — VMware VM control

Controls local VMware VMs via `vmrun`. On first use (or via `doctor`) it auto-locates vmrun (env var → cache → PATH → common install paths → Windows registry) and caches the result, handles WSL ↔ Windows path translation, GBK inventory decoding, and CRLF output. Works identically from Windows (Git Bash) and WSL.

`vmrun` must run on the machine that runs VMware. On a machine without VMware, `doctor` reports `vmrun: NOT FOUND`; that is expected. For VMs on another Windows host, see `reference/remote-windows-host.md`.

## Quick start

Script lives at `scripts/vmctl.sh` in this skill dir (both Windows Git Bash and WSL: `~/.agents/skills/vmctl/scripts/vmctl.sh`):

```bash
bash ~/.agents/skills/vmctl/scripts/vmctl.sh doctor                  # verify setup, (re)detect & cache vmrun path
bash ~/.agents/skills/vmctl/scripts/vmctl.sh list                    # all VMs + running state
bash ~/.agents/skills/vmctl/scripts/vmctl.sh start UbuntuServer1     # power on headless (nogui)
bash ~/.agents/skills/vmctl/scripts/vmctl.sh screenshot UbuntuServer1 ./ubuntu.png
bash ~/.agents/skills/vmctl/scripts/vmctl.sh stop UbuntuServer1      # soft shutdown
```

## Commands

| Command | Description |
|---|---|
| `doctor` | Show detected env/vmrun/inventory; force re-detection and refresh cache |
| `list` | List all inventory VMs with running/off state |
| `status <vm>` | Show power state of one VM |
| `start <vm> [--gui]` | Power on; `nogui` (default) runs headless, `--gui` opens the VMware window |
| `stop <vm> [soft\|hard]` | Shutdown; `soft` (default) = graceful in-guest, `hard` = power off |
| `suspend <vm> [soft\|hard]` | Suspend to memory |
| `reset <vm> [soft\|hard]` | Reboot the VM (must be running) |
| `ip <vm> [--wait]` | Guest IP (needs VMware Tools; `--wait` blocks until available) |
| `screenshot <vm> <out.png> [-u user] [-p pass]` | Save the VM console as PNG via `vmrun captureScreen` (greeter, lock screen, desktop) |
| `exec <vm> [-u user] [-p pass] -- <cmd...>` | Run a bash command inside the guest (Linux guests, needs VMware Tools) and print its output; exit code = guest exit code |
| `netcheck <vm> [-u user] [-p pass] [--fix-dhcp]` | Diagnose guest connectivity: VMnet subnet vs guest IP match, DHCP/NAT services, gateway/internet/DNS from inside the guest; `--fix-dhcp` switches static NICs to DHCP and re-checks |
| `snapshot <vm> <name>` | Create snapshot |
| `snapshots <vm> [--tree]` | List snapshots (hierarchical with `--tree`) |
| `revert <vm> <name>` | Restore VM to snapshot |
| `delsnap <vm> <name> [--children]` | Delete snapshot (and its children) |
| `upgrade [--force]` | Update this skill from GitHub; `--force` discards local changes |

## VM name matching

`<vm>` matches case-insensitively by: display name / vmx basename (no extension) / full .vmx path — exact match first, then unique substring. Any path style works: WSL `/mnt/e/...`, Git Bash `/e/...`, Windows `E:\...`. Ambiguous names error with candidates (exit 2); no match lists all known VMs (exit 1).

## Screens, guests and input

- **Linux guests** (`exec`, sudo, X displays, lock screens, clock): `reference/linux-guest.md`.
- **Screenshots** (choosing a method, black frames, burst capture, in-guest `xwd` with `scripts/xwd2png.py`), **typing**, and the **VMware VNC console** with `scripts/vncctl.py`: `reference/screenshots-and-input.md`.
- **Remote Windows host** (SSH or remote-exec, WMI detached starts, secrets on the wire, encrypted VMs, snapshot disk use): `reference/remote-windows-host.md`.

Rules for every VM task:

1. Keep secrets off command lines you do not control. Use stdin, or a `0600` file that the reader deletes after reading. vmrun's `-vp` and `-gp` values sit on its command line and are visible to local processes while it runs.
2. Check every screenshot before you use it. A PNG of about 1–2 KB is a black frame; compare the timestamp and content with the step.
3. Name temporary snapshots with a prefix and delete them when the task no longer needs them. Never delete the baseline snapshot (commonly `init`) without the owner's say-so.

## Notes

- `soft` stop/suspend/reset, `ip`, `exec` and `netcheck` need VMware Tools in the guest; use `hard` for guests without Tools.
- `exec`/`netcheck` need guest credentials: `-u <user> -p <pass>` flags, or `VMCTL_GUEST_USER`/`VMCTL_GUEST_PASS` env vars. Guest commands run via `/bin/bash` (Linux guests). `netcheck` exits `1` when the guest has no internet.
- `screenshot` reads the VM's display through vmrun, not the guest's X session. If vmrun reports a guest-auth error, add `-u/-p`. Encrypted VMs need `VMCTL_VM_PASS` (sent to vmrun as `-vp`). Some Linux guests come back black; fall back to in-guest `xwd`.
- Classic "VM has no network" cause that `netcheck` catches: the guest holds a static IP from an old NAT/host-only subnet (e.g. after a VMware upgrade reset the VMnet subnets) — `--fix-dhcp` switches it back to DHCP in one step.
- `stop`/`suspend` on an already-off VM are idempotent; `start` on a running VM is too.
- Snapshots and `revert` work on both running and powered-off VMs; `revert` restores the power state captured in the snapshot.
- Overrides: `VMCTL_VMRUN` (vmrun path), `VMCTL_INVENTORY` (inventory.vmls path), `VMCTL_VM_PASS` (encrypted VM password for `screenshot`). Legacy `VMWARE_VMRUN`/`VMWARE_INVENTORY` also honored.
- In WSL, calls go through Windows interop — identical effect to running on Windows, no extra setup.
- Remote Windows host: a VM started with `vmrun start` from an SSH or remote-exec session is a child of that session, so it dies when the session ends (guest logs show an abrupt `recv detected remote shutdown`). Start it detached via WMI `Win32_Process.Create`; see `reference/remote-windows-host.md`. (2026-12-10, UOS VM)
- Exit codes: `0` ok · `1` not found / operation failed / netcheck found no internet · `2` ambiguous VM name · `64` usage error.
