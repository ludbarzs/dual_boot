#!/usr/bin/env bash
# Hibernate Omarchy to disk and reboot directly into Windows via UEFI BootNext.
# Uses a temporary /run/systemd/sleep.conf.d/ drop-in so normal lid-close /
# manual hibernation still powers off instead of rebooting.

set -euo pipefail

SLEEP_DROPIN_DIR="/run/systemd/sleep.conf.d"
SLEEP_DROPIN="${SLEEP_DROPIN_DIR}/99-hibernate-reboot.conf"

if [[ ${EUID:-$(id -u)} -ne 0 ]]; then
  exec sudo /usr/local/bin/to-windows "$@"
fi

# Safety guard: refuse to switch if any NTFS partition on the Windows disk is mounted.
if findmnt -rn -t ntfs,ntfs3,fuseblk >/dev/null 2>&1; then
  echo "Refusing to switch: an NTFS partition is currently mounted. Unmount it first to avoid corruption." >&2
  exit 1
fi

# Find the UEFI boot entry for Windows Boot Manager dynamically.
# Capture efibootmgr output first so early awk exit never triggers SIGPIPE under pipefail.
efi_out="$(efibootmgr)"
win_boot_id="$(
  awk -F'[* ]+' '/Windows Boot Manager/ { sub(/^Boot/, "", $1); print $1; exit }' <<<"$efi_out"
)"

if [[ -z "$win_boot_id" ]]; then
  echo "Could not find 'Windows Boot Manager' in efibootmgr output." >&2
  exit 1
fi

cleanup() {
  rm -f "$SLEEP_DROPIN"
}
trap cleanup EXIT

mkdir -p "$SLEEP_DROPIN_DIR"
cat >"$SLEEP_DROPIN" <<'EOF'
[Sleep]
HibernateMode=reboot
EOF

efibootmgr --bootnext "$win_boot_id" >/dev/null

# Freeze Linux to swap and reboot straight into Windows.
# When Linux later resumes from hibernation, this command returns and the EXIT
# trap removes the temporary drop-in so future hibernations power off normally.
systemctl hibernate
