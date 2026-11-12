#!/bin/sh
# Compiles nano_controller.ino on this computer against a fake Arduino API
# and runs simulated checks (parser, watchdog, obstacle latch, buzzer).
# This is not a substitute for testing on the real Nano.
set -e
cd "$(dirname "$0")"
c++ -std=c++17 -Wall -Wextra -Wno-unused-parameter -I. -include Arduino.h -x c++ sim.cpp -o /tmp/nano_sim
/tmp/nano_sim
