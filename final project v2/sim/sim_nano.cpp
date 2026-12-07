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
static void drive(unsigned long ms, const char *cmd) { for (unsigned long t = 0; t < ms; t += 50) { send(cmd); run(50); } }
const char *TURN = "40.00,150.00,a\r\n";      // a PID turn command (avg 95)
const char *STRAIGHT = "95.00,95.00,w\r\n";
static bool straight95() { return g_pwm[5] == 95 && g_pwm[6] == 95; }
static bool turning() { return g_pwm[5] == 40 && g_pwm[6] == 150; }

int main() {
  dist(1, 999); dist(2, 999);
  setup();
  CHECK(g_pwm[5] == 0 && g_pwm[6] == 0);

  // 1. Power-on start: first 250 ms straight even though the PID says turn
  drive(200, TURN); CHECK(straight95());
  drive(100, TURN); CHECK(turning());              // after 250 ms: follows PID
  drive(500, TURN); CHECK(turning());

  // 2. Tape-loss STOP then tape found: no straight phase (keeps following)
  send("STOP\r\n"); run(5); CHECK(g_pwm[5] == 0);
  run(1500);
  drive(50, TURN); CHECK(turning());

  // 3. Laptop restarts (ESP32 sends STOP + "Client Disconnected."): straight again
  send("STOP\r\nClient Disconnected.\r\n"); run(10); CHECK(g_pwm[5] == 0);
  run(5000);
  drive(200, TURN); CHECK(straight95());
  drive(100, TURN); CHECK(turning());

  // 4. ESP32 reboot text also counts as a restart
  send("Camera initialized successfully.\r\nStation IP address = 192.168.50.227\r\n"); run(10);
  CHECK(g_pwm[5] == 0);
  drive(100, TURN); CHECK(straight95());
  drive(300, TURN); CHECK(turning());

  // 5. Obstacle: stop + tone, ignore commands, don't resume old move
  dist(1, STOP_CM - 2); drive(100, TURN);
  CHECK(g_pwm[5] == 0 && g_pwm[6] == 0); CHECK(obstacleLatched); CHECK(g_tone_hz == 2700);
  drive(1000, TURN); CHECK(g_pwm[5] == 0);
  dist(1, 999); drive(300, TURN); CHECK(g_pwm[5] == 0);   // not clear long enough
  // clears during this; the next commands go straight for 250 ms, then follow
  for (int i = 0; i < 20 && obstacleLatched; i++) drive(50, TURN);
  CHECK(!obstacleLatched); CHECK(g_tone_hz == 0);
  drive(100, TURN); CHECK(straight95());
  drive(250, TURN); CHECK(turning());

  // 6. just above STOP_CM doesn't stop; STOP_CM does (sensor 2)
  dist(2, STOP_CM + 1); drive(300, STRAIGHT); CHECK(straight95()); CHECK(!obstacleLatched);
  dist(2, STOP_CM); drive(100, STRAIGHT); CHECK(g_pwm[5] == 0); CHECK(obstacleLatched);
  dist(2, (STOP_CM + CLEAR_CM) / 2 + 1); drive(1000, STRAIGHT); CHECK(obstacleLatched);   // between STOP_CM and CLEAR_CM: stays stopped
  dist(2, 999);

  // 7. Wi-Fi safety stop: messages stop while moving -> stop after 0.5 s
  drive(1500, TURN); CHECK(!obstacleLatched); CHECK(turning());   // let section 6's obstacle clear
  run(450); CHECK(turning());                       // short gap: keeps going
  run(100); CHECK(g_pwm[5] == 0 && g_pwm[6] == 0); // 0.5 s silence: stopped
  run(2000); CHECK(g_pwm[5] == 0);                  // stays stopped
  drive(50, TURN); CHECK(turning());                // messages back: drives again
  // slow frames (250 ms apart) don't trigger it
  for (int i = 0; i < 8; i++) { send(TURN); run(250); } CHECK(turning());

  printf(fails ? "%d FAILED\n" : "v2 Nano sim: all checks passed\n", fails);
  return fails != 0;
}
