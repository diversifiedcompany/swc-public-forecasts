#!/usr/bin/env bash
# Independent media admission only. Keep the caller's official signed Ubuntu
# source restrictions. Existing indexes are tried before a bounded refresh.
admission_signed_install() {
  local rc
  if sudo timeout --kill-after=10s 180s apt-get "${apt_options[@]}" install -y --no-install-recommends "$@"; then
    return 0
  else
    rc=$?
  fi
  if [[ "$rc" == 124 ]]; then
    echo "Admission signed install timed out; one bounded retry"
  else
    echo "Admission signed install failed ($rc); refresh once"
    sudo timeout --kill-after=10s 70s apt-get "${apt_options[@]}" update -qq || return $?
  fi
  sudo timeout --kill-after=10s 120s apt-get "${apt_options[@]}" install -y --no-install-recommends "$@"
}
if [[ "${1:-}" == --self-test ]]; then
  set -euo pipefail
  apt_options=(-o Dir::Etc::sourcelist=/etc/apt/sources.list.d/ubuntu.sources -o Dir::Etc::sourceparts=-)
  sudo() {
    [[ "$*" == *"Dir::Etc::sourcelist=/etc/apt/sources.list.d/ubuntu.sources"* && "$*" == *"Dir::Etc::sourceparts=-"* ]] || return 99
    case " $* " in
      *" install "*)
        [[ "$*" == *"ffmpeg"* ]] || return 99
        if [[ "${#calls[@]}" == 0 ]]; then
          [[ "$*" == *"180s apt-get"* ]] || return 99
          calls+=(first)
          return "$first"
        fi
        [[ "$*" == *"120s apt-get"* ]] || return 99
        calls+=(retry)
        return "$retry";;
      *" update "*)
        [[ "$*" == *"70s apt-get"* ]] || return 99
        calls+=(refresh)
        return "$refresh";;
      *) return 99;;
    esac
  }
  calls=(); first=0; retry=0; refresh=0
  admission_signed_install ffmpeg
  [[ "${calls[*]}" == first ]]
  calls=(); first=124
  admission_signed_install ffmpeg
  [[ "${calls[*]}" == "first retry" ]]
  calls=(); first=100
  admission_signed_install ffmpeg
  [[ "${calls[*]}" == "first refresh retry" ]]
  calls=(); first=124; retry=124
  if admission_signed_install ffmpeg; then exit 1; else [[ "$?" == 124 ]]; fi
  [[ "${calls[*]}" == "first retry" ]]
  calls=(); first=100; refresh=100
  if admission_signed_install ffmpeg; then exit 1; else [[ "$?" == 100 ]]; fi
  [[ "${calls[*]}" == "first refresh" ]]
  echo "PASS: exact signed admission install, timeout retry, refresh and fail-closed paths"
fi
