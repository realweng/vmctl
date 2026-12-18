#!/bin/bash
# Scenario tests for `vmctl.sh screenshot` using a stub vmrun (no VMware needed).
set -u
V=${VMCTL_UNDER_TEST:-$(cd "$(dirname "$0")/.." && pwd)/scripts/vmctl.sh}
T=$(mktemp -d)
trap 'rm -rf "$T"' EXIT
mkdir -p "$T/out"
cat > "$T/vmrun" <<'EOF'
#!/bin/bash
printf '%s\n' "$*" >> "${STUB_LOG:?}"
if [ "$1" = list ]; then echo "Total running VMs: 1"; echo "/Users/t/vm/Kylin/Ubuntu.vmx"; exit 0; fi
while [ $# -gt 0 ] && [ "$1" != captureScreen ]; do shift; done
[ $# -ge 3 ] || exit 64
if [ "${STUB_FAIL:-0}" = 1 ]; then echo "Error: stub failure" >&2; exit 1; fi
printf '\211PNG\r\n\032\nSTUB' > "$3"
EOF
chmod +x "$T/vmrun"
printf '%s\n' 'vmlist1.config = "/Users/t/vm/Kylin/Ubuntu.vmx"' 'vmlist1.DisplayName = "Kylin"' \
  'vmlist2.config = "/Users/t/vm/UOS/UOS.vmx"' 'vmlist2.DisplayName = "UOS"' > "$T/inventory.vmls"
export VMCTL_VMRUN="$T/vmrun" VMCTL_INVENTORY="$T/inventory.vmls" STUB_LOG="$T/stub.log"
unset VMCTL_VM_PASS VMCTL_GUEST_USER VMCTL_GUEST_PASS STUB_FAIL

pass=0; fail=0
check() { # check <name> <expected-rc> <actual-rc> <expected-substring-in-log-or-output> <haystack>
  local name=$1 erc=$2 arc=$3 needle=$4 hay=$5
  if [ "$erc" = "$arc" ] && { [ -z "$needle" ] || printf '%s' "$hay" | grep -qF -- "$needle"; }; then
    pass=$((pass+1)); echo "PASS $name"
  else
    fail=$((fail+1)); echo "FAIL $name (rc=$arc want $erc; want '$needle')"; printf '%s\n' "$hay" | sed 's/^/     | /'
  fi
}
run() { : > "$STUB_LOG"; OUT=$("$@" 2>&1); RC=$?; LOG=$(cat "$STUB_LOG"); }

run /bin/bash "$V" screenshot Kylin "$T/out/a.png"
check "basic capture rc" 0 "$RC" "saved to $T/out/a.png" "$OUT"
check "basic capture writes file" 0 "$([ -s "$T/out/a.png" ] && echo 0 || echo 1)" "" ""
check "basic capture vmrun argv" 0 0 "captureScreen /Users/t/vm/Kylin/Ubuntu.vmx $T/out/a.png" "$LOG"

run /bin/bash "$V" screenshot Kylin "$T/out/b.png" -u wxg -p secret
check "guest creds passed to vmrun" 0 "$RC" "-gu wxg -gp secret captureScreen" "$LOG"

run env VMCTL_VM_PASS=vmpw /bin/bash "$V" screenshot Kylin "$T/out/c.png"
check "encrypted VM password passed as -vp" 0 "$RC" "-vp vmpw captureScreen" "$LOG"

run env VMCTL_GUEST_USER=wxg VMCTL_GUEST_PASS=pw /bin/bash "$V" screenshot Kylin "$T/out/d.png"
check "guest creds from env" 0 "$RC" "-gu wxg -gp pw captureScreen" "$LOG"

run /bin/bash "$V" screenshot Kylin "$T/out/e.png" -u wxg
check "-u without password is a usage error" 64 "$RC" "guest password required" "$OUT"

run /bin/bash "$V" screenshot Kylin "$T/out/g.png" -p pw
check "-p without -u is a usage error" 64 "$RC" "guest user required with -p" "$OUT"

run /bin/bash "$V" screenshot UOS "$T/out/u.png"
check "VM not running" 1 "$RC" "UOS is not running" "$OUT"

run /bin/bash "$V" screenshot Kylin "$T/nope/x.png"
check "missing output directory" 1 "$RC" "output directory does not exist" "$OUT"

run /bin/bash "$V" screenshot Kylin "$T/out/x.png" --foo
check "unknown option" 64 "$RC" "unknown option '--foo'" "$OUT"

run /bin/bash "$V" screenshot Kylin
check "missing output argument" 64 "$RC" "usage: vmctl.sh screenshot" "$OUT"

run env STUB_FAIL=1 /bin/bash "$V" screenshot Kylin "$T/out/f.png"
check "vmrun failure is reported" 1 "$RC" "captureScreen failed" "$OUT"

cd "$T/out" || exit 1
run /bin/bash "$V" screenshot Kylin rel.png
cd "$OLDPWD" || exit 1
check "relative output path becomes absolute" 0 "$RC" "captureScreen /Users/t/vm/Kylin/Ubuntu.vmx $T/out/rel.png" "$LOG"

run /bin/bash "$V" help
check "help lists screenshot" 0 "$RC" "vmctl.sh screenshot <vm> <out.png>" "$OUT"

echo "passed=$pass failed=$fail"
[ "$fail" -eq 0 ]
