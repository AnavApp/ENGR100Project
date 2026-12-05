#!/bin/sh
# Compiles the v2 Nano sketch on this computer against a fake Arduino API and
# runs simulated checks (obstacle stop, straight start). Not a substitute for the rover.
set -e
cd "$(dirname "$0")"
OUT="${TMPDIR:-/tmp}/rover_sim_v2"
mkdir -p "$OUT"
c++ -std=c++17 -Wall -Wextra -Wno-unused-parameter -I. -include Arduino.h -x c++ sim_nano.cpp -o "$OUT/sim_nano" && "$OUT/sim_nano"
