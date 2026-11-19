// Checks the ESP32's is_number() filter from pid_esp32.ino. Run with ./run.sh
#include "Arduino.h"
#include <algorithm>
#include <cstdio>
#include "is_number_extracted.h"

using std::clamp;
#define constrain clamp
#include "steering_extracted.h"
#include "hold_extracted.h"

int main() {
  int fails = 0;
  if (!hold_is_fresh(300, 300) || !hold_is_fresh(350, 1050) ||
      hold_is_fresh(401, 401) || hold_is_fresh(100, 1400)) fails++;
  const char *good[] = {"12.50", "-3.10", "0", "0.00", "-0.5", "250"};
  const char *bad[] = {"", "-", ".", "1e-05", "abc", "1.2.3", "STOPP", "12,5", "--1", " 1"};
  for (const char *g : good) if (!is_number(String(g))) { printf("FAIL should accept %s\n", g); fails++; }
  for (const char *b : bad) if (is_number(String(b))) { printf("FAIL should reject '%s'\n", b); fails++; }
  int left, right;
  if (steering_speeds(0, false, left, right) != 'w' || left != BASE_SPEED || right != BASE_SPEED) fails++;
  if (steering_speeds(29, false, left, right) != 'w') fails++;
  if (steering_speeds(30, true, left, right) != 'a' || left != BASE_SPEED - 23 || right != BASE_SPEED + 23) fails++;
  if (steering_speeds(-29, false, left, right) != 'w') fails++;
  if (steering_speeds(-30, true, left, right) != 'd' || left != BASE_SPEED + 23 || right != BASE_SPEED - 23) fails++;
  if (steering_speeds(0, true, left, right) != 'w' || left != BASE_SPEED - 15 || right != BASE_SPEED + 15) fails++;
  if (steering_speeds(0, false, left, right) != 'w' || left != BASE_SPEED || right != BASE_SPEED) fails++;
  printf(fails ? "%d FAILURES\n" : "all ESP32 parse and steering checks passed\n", fails);
  return fails ? 1 : 0;
}
