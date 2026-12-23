#!/usr/bin/env bash
# Presenter setup only. Use the calling workflow's official signed Ubuntu
# sources/options. Never bypass apt authentication, package hashes or locks.
swc_apt_refresh() {
  sudo timeout --kill-after=10s 90s apt-get "${apt_options[@]}" update -qq
}
swc_apt_install() {
  sudo timeout --kill-after=10s 180s apt-get "${apt_options[@]}" install -y -qq --no-install-recommends "$@"
}
swc_signed_install() {
  local rc
  if ! swc_apt_refresh; then
    echo "Retrying bounded package index refresh"
    swc_apt_refresh || return $?
  fi
  if swc_apt_install "$@"; then
    return 0
  else
    rc=$?
  fi
  # A timeout alone is not evidence that the just-verified indexes are stale.
  # Avoid another network refresh on that failure path, as seen Dec 21 11 AM.
  # apt still verifies the downloaded package hashes and signatures on retry.
  if [[ "$rc" == 124 ]]; then
    echo "Signed package installation timed out; one bounded retry using the refreshed signed indexes"
  else
    echo "Signed package installation failed ($rc); refresh once before bounded retry"
    swc_apt_refresh || return $?
  fi
  swc_apt_install "$@"
}
if [[ "${1:-}" == --self-test ]]; then
  set -euo pipefail
  calls=()
  refresh_rcs=(0)
  install_rcs=(124 0)
  swc_apt_refresh() {
    calls+=(refresh)
    local rc="${refresh_rcs[0]}"
    refresh_rcs=("${refresh_rcs[@]:1}")
    return "$rc"
  }
  swc_apt_install() {
    calls+=(install)
    [[ "$*" == "ffmpeg espeak-ng" ]] || return 99
    local rc="${install_rcs[0]}"
    install_rcs=("${install_rcs[@]:1}")
    return "$rc"
  }
  swc_signed_install ffmpeg espeak-ng
  [[ "${calls[*]}" == "refresh install install" ]]
  calls=(); refresh_rcs=(0 0); install_rcs=(100 0)
  swc_signed_install ffmpeg espeak-ng
  [[ "${calls[*]}" == "refresh install refresh install" ]]
  calls=(); refresh_rcs=(124 0); install_rcs=(0)
  swc_signed_install ffmpeg espeak-ng
  [[ "${calls[*]}" == "refresh refresh install" ]]
  calls=(); refresh_rcs=(124 124); install_rcs=()
  if swc_signed_install ffmpeg espeak-ng; then exit 1; else [[ "$?" == 124 ]]; fi
  [[ "${calls[*]}" == "refresh refresh" ]]
  calls=(); refresh_rcs=(0); install_rcs=(124 124)
  if swc_signed_install ffmpeg espeak-ng; then exit 1; else [[ "$?" == 124 ]]; fi
  [[ "${calls[*]}" == "refresh install install" ]]
  calls=(); refresh_rcs=(0 124); install_rcs=(100)
  if swc_signed_install ffmpeg espeak-ng; then exit 1; else [[ "$?" == 124 ]]; fi
  [[ "${calls[*]}" == "refresh install refresh" ]]
  echo "PASS: six signed-apt retry and fail-closed paths"
fi
