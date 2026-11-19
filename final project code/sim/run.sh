#!/bin/sh
# Compiles the rover sketches on this computer against a fake Arduino API and
# runs simulated checks. Not a substitute for testing on the real boards.
set -e
cd "$(dirname "$0")"
OUT="${TMPDIR:-/tmp}/rover_sim"
mkdir -p "$OUT"
# Extract the ESP32 code that does not require camera or Wi-Fi libraries.
awk '/^bool is_number/,/^}/' ../pid_esp32/pid_esp32.ino > "$OUT/is_number_extracted.h"
awk '/^#define (K_P|K_I|K_D|INTEGRAL_LIMIT|BASE_SPEED|TOP_SPEED|INFLECTION_POINT|PID_DT) /; /^char steering_speeds/,/^}/' \
  ../pid_esp32/pid_esp32.ino > "$OUT/steering_extracted.h"
awk '/^const unsigned long (HOLD_FRESH_MS|MAX_HOLD_MS) /; /^bool hold_is_fresh/,/^}/' \
  ../pid_esp32/pid_esp32.ino > "$OUT/hold_extracted.h"
FLAGS="-std=c++17 -Wall -Wextra -Wno-unused-parameter -I. -I$OUT -include Arduino.h -x c++"
c++ $FLAGS sim_nano.cpp -o "$OUT/sim_nano" && "$OUT/sim_nano"
c++ $FLAGS sim_esp32_parse.cpp -o "$OUT/sim_esp32_parse" && "$OUT/sim_esp32_parse"
