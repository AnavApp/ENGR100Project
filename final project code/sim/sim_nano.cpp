// Simulation checks for pid_receive_arduino.ino. Run with ./run.sh
#include "Arduino.h"
unsigned long g_millis = 0; int g_pin[32]; int g_pwm[32]; unsigned long g_pulse_us[32];
unsigned int g_tone_hz = 0; FakeSerial Serial;
#include "../pid_receive_arduino/pid_receive_arduino.ino"
#include <cstdio>
static int fails = 0;
#define CHECK(c) do { if (!(c)) { printf("FAIL line %d: %s\n", __LINE__, #c); fails++; } } while (0)
static void send(const char *s) { for (const char *p = s; *p; p++) Serial.in.push_back(*p); }
static void run(unsigned long ms) { for (unsigned long i = 0; i < ms; i++) { g_millis++; loop(); } }
static void dist(int sensor, int cm) { g_pulse_us[sensor == 1 ? A1 : A3] = cm >= 999 ? 0 : (unsigned long)cm * 58; }
// Drive for `ms` milliseconds, sending a PID command every 60 ms like the laptop does.
static void drive(unsigned long ms, const char *cmd = "100.00,100.00,w\r\n") {
  for (unsigned long t = 0; t < ms; t += 60) { send(cmd); run(60); } }

int main() {
  dist(1, 999); dist(2, 999);
  setup();
  CHECK(g_pwm[5] == 0 && g_pwm[6] == 0);

  // Lab behaviour unchanged: ESP32 PID format drives both sides forward
  send("120.00,80.00,a\r\n"); run(5);
  CHECK(g_pwm[5] == 120 && g_pwm[6] == 80 + RIGHT_BOOST);   // right side gets its boost
  CHECK(g_pin[7] == HIGH && g_pin[8] == LOW && g_pin[9] == LOW && g_pin[11] == HIGH);

  // Right boost: 0 stays stopped, high values capped at 255
  send("100.00,0.00,w\r\n"); run(5); CHECK(g_pwm[5] == 100 && g_pwm[6] == 0);
  send("100.00,300.00,w\r\n"); run(5); CHECK(g_pwm[6] == 255);

  // STOP still works
  send("STOP\r\n"); run(5); CHECK(g_pwm[5] == 0 && g_pwm[6] == 0);

  // Watchdog: messages stop while moving -> stop within 500 ms
  send("100.00,100.00,w\r\n"); run(5); CHECK(g_pwm[5] == 100);
  run(400); CHECK(g_pwm[5] == 100);
  run(150); CHECK(g_pwm[5] == 0);

  // Unreadable text (e.g. ESP32 "Client Disconnected.") stops the car
  drive(200); CHECK(g_pwm[5] == 100);
  send("Client Disconnected.\r\n"); run(5); CHECK(g_pwm[5] == 0);

  // LOST: stop + 3 beeps at 1800 Hz
  drive(200); send("LOST\r\n"); run(5);
  CHECK(g_pwm[5] == 0); CHECK(g_tone_hz == 1800);
  run(1300); CHECK(g_tone_hz == 0);

  // ARRIVED: stop + beeps at 3200 Hz
  drive(200); send("ARRIVED\r\n"); run(5);
  CHECK(g_pwm[5] == 0); CHECK(g_tone_hz == 3200);
  run(500); CHECK(g_tone_hz == 0);

  // Obstacle on sensor 2 (forward-right): stop + continuous tone
  drive(200); CHECK(g_pwm[5] == 100);
  dist(2, 10); drive(240);
  CHECK(g_pwm[5] == 0); CHECK(g_tone_hz == 2700); CHECK(obstacleLatched);
  // Drive commands ignored while it is there
  drive(600); CHECK(g_pwm[5] == 0);
  // Cleared: must stay clear 500 ms before drive commands work again
  dist(2, 999); drive(300); CHECK(g_pwm[5] == 0);
  drive(600); CHECK(!obstacleLatched); CHECK(g_pwm[5] == 100); CHECK(g_tone_hz == 0);

  // Obstacle on sensor 1 (forward-left) too
  dist(1, 12); drive(240); CHECK(g_pwm[5] == 0 && obstacleLatched);
  dist(1, 999); drive(900); CHECK(g_pwm[5] == 100);

  // The first close reading stops and starts the tone on that same loop.
  // A partial drive command must not prevent the next sonar sample.
  while (nextSensor != 0 || g_millis - lastPingMs < SONAR_PERIOD_MS - 1) run(1);
  dist(1, STOP_CM);
  send("100,");
  run(1);
  CHECK(obstacleLatched && g_pwm[5] == 0 && g_pwm[6] == 0 && g_tone_hz == OBSTACLE_HZ);
  send("100,w\n"); run(1);
  dist(1, 999);
  run(700);
  CHECK(!obstacleLatched);
  send("100,80,s\n"); run(1);
  CHECK(g_pwm[5] == 0 && g_pwm[6] == 0);  // no retrace after an obstacle stop
  send("100,80,a\n"); run(1);
  send("LOST\n100,80,s\n"); run(1);
  CHECK(g_pwm[5] == 100 && g_pwm[6] == 80 + RIGHT_BOOST);
  CHECK(g_pin[7] == LOW && g_pin[8] == HIGH && g_pin[9] == HIGH && g_pin[11] == LOW);
  send("STOP\n"); run(1);
  CHECK(g_pwm[5] == 0 && g_pwm[6] == 0);

  // Something between 15 and 20 cm while clearing keeps it latched (hysteresis)
  dist(1, 10); drive(240); CHECK(obstacleLatched);
  dist(1, 17); drive(1000); CHECK(obstacleLatched); CHECK(g_pwm[5] == 0);
  dist(1, 999); drive(900); CHECK(!obstacleLatched);

  printf(fails ? "%d FAILURES\n" : "all Nano simulation checks passed\n", fails);
  return fails ? 1 : 0;
}
