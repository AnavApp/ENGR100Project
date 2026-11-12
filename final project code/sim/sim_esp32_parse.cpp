// Checks the ESP32's is_number() filter from pid_esp32.ino. Run with ./run.sh
#include "Arduino.h"
#include <cstdio>
#include "is_number_extracted.h"
int main() {
  int fails = 0;
  const char *good[] = {"12.50", "-3.10", "0", "0.00", "-0.5", "250"};
  const char *bad[] = {"", "-", ".", "1e-05", "abc", "1.2.3", "STOPP", "12,5", "--1", " 1"};
  for (const char *g : good) if (!is_number(String(g))) { printf("FAIL should accept %s\n", g); fails++; }
  for (const char *b : bad) if (is_number(String(b))) { printf("FAIL should reject '%s'\n", b); fails++; }
  printf(fails ? "%d FAILURES\n" : "all ESP32 parse checks passed\n", fails);
  return fails ? 1 : 0;
}
