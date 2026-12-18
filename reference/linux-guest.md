# Linux guests (Ubuntu, Kylin, UOS)

## Running commands

- `vmctl exec <vm> -u <user> -p <pass> -- <command>` runs bash through `runScriptInGuest` and prints its output. The exit status is the guest's. It needs VMware Tools.
- For long jobs, start the script without waiting and collect the result later: `vmrun -gu <user> -gp <pass> runScriptInGuest <vmx> -noWait /bin/bash "<script>"`. `-noWait` goes after the `.vmx` path; without it vmrun blocks until the script ends. Have the script write its result to a file and fetch it with `copyFileFromGuestToHost`.
- Give a guest script its secrets through a `0600` file that the script reads and deletes, or through stdin when the script reads it with `read`. Never as an argument: `/proc/<pid>/cmdline` is readable by every local user.

## sudo

- `printf '%s\n' "$pw" | sudo -S -p '' <command>` supplies the password.
- Some PAM stacks, including custom ones, prompt twice. If a second prompt appears, feed the password twice. Some wrappers append a status line to sudo output; strip it before parsing.
- `sudo -S` reads one line from stdin, and whatever is left goes to the next reader. A script piped through the same stdin therefore receives the password line. Put scripts in files instead.
- A pipeline's status is that of its last command. Check `${PIPESTATUS[@]}` or the output.

## Displays: desktop session vs greeter

- Desktop session: the user's own display (usually `:0`) and cookie. Run X tools as that user:
  `runuser -u <user> -- env DISPLAY=:0 XAUTHORITY=$HOME/.Xauthority XDG_RUNTIME_DIR=/run/user/<uid> <command>`
  Root without that cookie cannot see the windows (observed on UOS, where root-run xdotool found nothing).
- Greeter and lock screens run on their own X display. lightdm keeps their cookies under `/var/run/lightdm/root/` (root only), one file per display:
  `sudo env DISPLAY=:1 XAUTHORITY=/var/run/lightdm/root/:1 <command>`
  Switching user starts the greeter on a new display number. Pick the newest cookie with `ls -t /var/run/lightdm/root/:*` instead of assuming `:0`.
- Run `xdotool getdisplaygeometry` before computing click coordinates. A screenshot can be scaled relative to the framebuffer.

## Input automation

- Find windows by the class half of `WM_CLASS`: `xdotool search --onlyvisible --classname <class>`. For example, the UOS lock screen's class is `org.deepin.dde.lock`; the short name `dde-lock` matched nothing (observed).
- Type secrets from a file: `xdotool type --file <file>`, never as an argument.
- Keyring prompts and first-login tips windows take the keystrokes. Close them before the test (observed on Kylin and UOS).
- Frontends can lag behind input (observed with long text in a form). Wait between the click and the typing, and check focus with a screenshot first.

## Lock screens and session state

- Kylin's and UOS's lock screens do not reliably set logind's `LockedHint`. Detect the lock by process (`pgrep -f ukui-screensaver-dialog`; `ps -C` truncates names to 15 characters and misses it) or by a visible window.

## Clock

- Kylin and UOS guests used for testing run without NTP. After the host sleeps, `sudo hwclock --hctosys` resets the system clock from the hardware clock. Confirm the result with `date`.

## Distribution notes (observed)

- Kylin: `vmrun captureScreen` returned a black frame while X had content. Capture with in-guest `xwd` instead.
- UOS (DDE): `xwd -root` returns black while window effects are on, because the compositor draws elsewhere. Turn compositing off for the capture: find the `compositingEnabled` property of `com.deepin.wm` with `gdbus introspect --session --dest com.deepin.wm --object-path /com/deepin/wm`, set it to `false` on the desktop user's session bus, capture, then set it back to `true`.
- Newly created local accounts show first-login windows (UOS tips wizard, Kylin "new features" dialog). Dismiss them before GUI tests.
