# Screenshots, typing and the VMware VNC console

## Pick a method

| Need | Use | Watch out for |
|---|---|---|
| What the VM console shows: boot, greeter, lock screen, desktop | `vmctl screenshot` (vmrun `captureScreen`) | Black on some Linux guests (Kylin, observed). Some guest setups need `-u/-p`. Encrypted VMs need `VMCTL_VM_PASS`. |
| Exact X pixels inside a Linux guest, including the greeter | in-guest `xwd -root`, converted with `scripts/xwd2png.py` | Needs the right cookie (session user, or root with the lightdm cookie). Black under DDE compositing (UOS desktop). |
| Typing into a Linux console | guest `xdotool type --file` (desktop), `vmrun typeKeystrokesInGuest`, or the VNC client `scripts/vncctl.py` | VNC has no password. See its section. |

Start with `vmctl screenshot`. If the frame is black, try in-guest `xwd`. On a UOS desktop, `captureScreen` showed the real picture when `xwd` was black (observed), so the two methods complement each other. Check every frame before you use it.

## vmctl screenshot

```bash
bash ~/.agents/skills/vmctl/scripts/vmctl.sh screenshot <vm> ./01-boot.png
bash ~/.agents/skills/vmctl/scripts/vmctl.sh screenshot <vm> ./02-greeter.png -u <guest-user> -p <guest-pass>
VMCTL_VM_PASS=<vm-password> bash ~/.agents/skills/vmctl/scripts/vmctl.sh screenshot <vm> ./03-encrypted.png
```

The PNG is written by the VMware host process, so the output path must be one that process can write. The `-p` and `VMCTL_VM_PASS` values still reach vmrun on its command line; env vars only keep them out of your own shell history.

On a remote host, either run vmctl there, or call `vmrun captureScreen <vmx> <host-path.png>` on the host, download the file, then delete the remote copy.

## In-guest xwd (Linux)

Desktop session, as the session user:

```bash
runuser -u <user> -- env DISPLAY=:0 XAUTHORITY="$HOME/.Xauthority" xwd -root -silent -out /var/tmp/shot.xwd
```

Greeter or lock screen, as root with the lightdm cookie (pick the newest display):

```bash
sudo env DISPLAY=:1 XAUTHORITY=/var/run/lightdm/root/:1 xwd -root -silent -out /var/tmp/shot.xwd
```

Then compress, copy the file to the host (`copyFileFromGuestToHost` or `scp`), delete the guest copy, and convert on the host:

```bash
gzip -c /var/tmp/shot.xwd > shot.xwd.gz
python3 ~/.agents/skills/vmctl/scripts/xwd2png.py shot.xwd.gz shot.png
```

- Delete any earlier local copy before pulling. When `xwd` fails, an old file can be pulled and reported as the new frame (observed).
- A real full-screen capture is tens of KB or more. Files of about 1.5 KB were black frames (observed).

## Black frame procedure

1. `vmctl screenshot`. Black? Go to step 2.
2. In-guest `xwd`: as the session user for the desktop, or as root with the lightdm cookie for the greeter and lock screen.
3. Still black on a DDE desktop? Turn compositing off for the capture, then restore it.
4. Read the frame. Its time and content must match the step.

## Transient UI

- Toasts can disappear in about 3 s, and some notices last only a few seconds. Trigger the action without consuming the state, then capture a frame every 2–3 s until it is gone. A remote capture took 2–3 s each.
- Name frames by sequence (`burst-01.png`, …) and pick the one that shows the state, not the one you expected.

## Typing into a console

1. Desktop session: `xdotool type --file <file>` as the session user (see `linux-guest.md`).
2. `vmrun typeKeystrokesInGuest <vmx> <text>` uses guest operations, so it needs VMware Tools and guest credentials. It was refused on an encrypted VM (see `remote-windows-host.md`). One helper script used it for a password on an unencrypted UOS guest; long text went through VNC instead.
3. VMware VNC console, below.

## VMware VNC console (input only)

VMware Workstation has a built-in VNC server, enabled per VM in its `.vmx`. `scripts/vncctl.py` sends keys and clicks to it. It cannot read the framebuffer, so use `captureScreen` or `xwd` for pictures.

Enable it while the VM is powered off:

```
RemoteDisplay.vnc.enabled = "TRUE"
RemoteDisplay.vnc.port = "5901"
```

Check these key names against your VMware version. Power the VM on, then confirm the listener on the host, for example with `Get-NetTCPConnection -State Listen -LocalPort 5901`, and make sure it is bound to an address you can reach. A loopback-only listener can be reached through an SSH tunnel: `ssh -L 5901:127.0.0.1:5901 <host>`.

Use it:

```bash
export VNC_HOST=<host> VNC_PORT=5901
V=~/.agents/skills/vmctl/scripts/vncctl.py
python3 $V info
printf '%s' "$secret" | python3 $V type-stdin      # no trailing newline, so no Enter is typed
python3 $V key enter
python3 $V click 640 400
```

Finish: remove both lines, check that `grep -c 'RemoteDisplay.vnc' <vmx>` prints `0`, restart the VM, and confirm the port no longer listens.

Security. The console offered no password (security type None). Anyone who can reach the port can type into the VM. Keep the listener on loopback or a trusted network, keep the window short, and note when you enabled and removed it.

Limits. Only security type None is supported. The Shift mapping assumes a US layout. Only ASCII text is typed. The client was validated against VMware's built-in server only.

Observed: a 148-character string typed through this channel was accepted by the UI. The first click after focusing a frontend was swallowed, so click, check focus with a screenshot, then type.

## Evidence hygiene

- Name frames by step (`NN-<step>.png`) and keep an index: step, file, and the log assertion that matches it.
- Clear password fields before capturing, and type secrets from files. Check the first frame of a password prompt for masking.
- Delete remote temporary frames once copied back.
- Reports embed the screenshots with relative paths, and any step without a visible UI says so explicitly.
