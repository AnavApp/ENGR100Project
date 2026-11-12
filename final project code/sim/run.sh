#!/bin/sh
# Compiles the rover sketches on this computer against a fake Arduino API and
# runs simulated checks. Not a substitute for testing on the real boards.
set -e
cd "$(dirname "$0")"
OUT="${TMPDIR:-/tmp}/rover_sim"
mkdir -p "$OUT"
# Pull is_number() out of the ESP32 sketch (the rest needs ESP32 libraries).
awk '/^bool is_number/,/^}/' ../pid_esp32/pid_esp32.ino > "$OUT/is_number_extracted.h"
FLAGS="-std=c++17 -Wall -Wextra -Wno-unused-parameter -I. -I$OUT -include Arduino.h -x c++"
c++ $FLAGS sim_nano.cpp -o "$OUT/sim_nano" && "$OUT/sim_nano"
c++ $FLAGS sim_esp32_parse.cpp -o "$OUT/sim_esp32_parse" && "$OUT/sim_esp32_parse"
