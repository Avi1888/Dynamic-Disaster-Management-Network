#!/usr/bin/env bash
# Exercise the live Ryu ON/OFF API; OFF is always requested on exit.
set -u
LOG="$(dirname "$0")/emergency_api_on_off.txt"
URL=http://127.0.0.1:8080/emergency
off() {
  printf '\n--- emergency OFF cleanup ---\n' >> "$LOG"
  curl --max-time 5 -sS -i -X POST "$URL/off" >> "$LOG" 2>&1
}
trap off EXIT
{
  printf 'timestamp_utc='; date -u +%Y-%m-%dT%H:%M:%SZ
  printf '\n--- initial status ---\n'
  curl --max-time 5 -sS -i "$URL/status"
  printf '\n--- emergency ON ---\n'
  curl --max-time 8 -sS -i -X POST "$URL/on"
  printf '\n--- status while ON ---\n'
  curl --max-time 5 -sS -i "$URL/status"
  printf '\n--- emergency OFF ---\n'
  curl --max-time 8 -sS -i -X POST "$URL/off"
  printf '\n--- final status ---\n'
  curl --max-time 5 -sS -i "$URL/status"
} > "$LOG" 2>&1
