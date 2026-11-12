// Host simulation of nano_controller.ino. Run with ./run.sh (needs a C++ compiler).
#include "Arduino.h"
unsigned long g_millis = 0; int g_pin[32]; int g_pwm[32]; unsigned long g_pulse_us[32];
unsigned int g_tone_hz = 0; FakeSerial Serial;
#include "../../nano_controller/nano_controller.ino"
#include <cstdio>
static int fails = 0;
#define CHECK(c) do { if (!(c)) { printf("FAIL line %d: %s\n", __LINE__, #c); fails++; } } while (0)
static void send(const char *s) { for (const char *p = s; *p; p++) Serial.in.push_back(*p); }
static void run(unsigned long ms) { for (unsigned long i = 0; i < ms; i++) { g_millis++; loop(); } }
static void setDist(int s, int cm) { g_pulse_us[s == 1 ? A1 : A2 + 1] = cm >= 999 ? 0 : (unsigned long)cm * 58; }
static bool has(const char *s) { return Serial.out.find(s) != std::string::npos; }
int main() {
  setDist(1, 999); setDist(2, 999);
  setup();
  CHECK(has("EV,BOOT\n"));
  // 1. Move: left fwd pins 7H 8L, right fwd 9L 11H
  Serial.out.clear(); send("M,80,80\n"); run(5);
  CHECK(g_pwm[5] == 80 && g_pwm[6] == 80);
  CHECK(g_pin[7] == HIGH && g_pin[8] == LOW && g_pin[9] == LOW && g_pin[11] == HIGH);
  // 2. Watchdog stops after 300 ms, reports once
  run(310); CHECK(g_pwm[5] == 0 && g_pwm[6] == 0); CHECK(has("EV,WATCHDOG\n"));
  size_t n = Serial.out.find("EV,WATCHDOG"); run(400); CHECK(Serial.out.find("EV,WATCHDOG", n + 1) == std::string::npos);
  // 3. Reverse left / forward right
  send("M,-80,80\n"); run(2); CHECK(g_pwm[5] == 80 && g_pin[7] == LOW && g_pin[8] == HIGH && g_pin[9] == LOW && g_pin[11] == HIGH);
  // 4. Bad commands stop and report
  const char *bad[] = {"hello\n", "M,300,0\n", "M,1\n", "M,1,2,3\n", "M, 1,2\n", "BEEP,5\n", "M,+1,2\n", "stop\n",
                       "0123456789012345678901234567890123456789\n"};
  for (const char *b : bad) { send("M,50,50\n"); run(2); Serial.out.clear(); send(b); run(2);
    if (!(g_pwm[5] == 0 && has("EV,BADCMD"))) { printf("FAIL bad cmd: %s", b); fails++; } }
  // 5. Blank lines and \r\n are fine
  Serial.out.clear(); send("\r\n\nM,60,-60\r\n"); run(2); CHECK(g_pwm[5] == 60 && g_pwm[6] == 60 && !has("BADCMD"));
  CHECK(g_pin[9] == HIGH && g_pin[11] == LOW);
  // 6. Obstacle on sensor 2 latches, buzzer on
  send("M,80,80\n"); Serial.out.clear(); setDist(2, 10);
  for (int i = 0; i < 20; i++) { send("HB\n"); run(10); }
  CHECK(has("EV,OBSTACLE,2,10\n")); CHECK(g_pwm[5] == 0); CHECK(g_tone_hz == 2700);
  // 6b. Moves ignored while latched
  send("M,80,80\n"); run(2); CHECK(g_pwm[5] == 0);
  // 7. RESUME refused while blocked
  Serial.out.clear(); send("RESUME\n"); run(2); CHECK(has("EV,OBSTACLE,2,10\n"));
  // 8. Clear -> EV,CLEAR, buzzer off, still latched
  Serial.out.clear(); setDist(2, 999);
  for (int i = 0; i < 20; i++) { send("HB\n"); run(10); }
  CHECK(has("EV,CLEAR\n")); CHECK(g_tone_hz == 0);
  send("M,80,80\n"); run(2); CHECK(g_pwm[5] == 0);
  // 9. RESUME then move works
  Serial.out.clear(); send("RESUME\n"); run(2); CHECK(has("EV,CLEAR\n"));
  send("M,80,80\n"); run(2); CHECK(g_pwm[5] == 80);
  // 10. Single glitch reading does not latch (median of 3)
  Serial.out.clear(); setDist(1, 5); send("HB\n"); run(31); setDist(1, 999);
  for (int i = 0; i < 20; i++) { send("M,80,80\n"); run(10); }
  CHECK(!has("OBSTACLE")); CHECK(g_pwm[5] == 80);
  // 11. Beep pattern 2: 1800 Hz on, then off, 3 times, total 1200 ms
  send("BEEP,2\n"); run(2); CHECK(g_tone_hz == 1800);
  for (int i = 0; i < 13; i++) { send("HB\n"); run(100); } CHECK(g_tone_hz == 0);
  // 12. Distance report format
  CHECK(has("D,999,999\n"));
  printf(fails ? "%d FAILURES\n" : "all simulation checks passed\n", fails);
  return fails ? 1 : 0;
}
