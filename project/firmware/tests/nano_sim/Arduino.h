// Minimal host-side fake of the Arduino API, for simulation tests only.
#pragma once
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <string>
#include <deque>
typedef uint8_t byte;
#define HIGH 1
#define LOW 0
#define OUTPUT 1
#define INPUT 0
enum { A0 = 14, A1, A2, A3 };
extern unsigned long g_millis;
extern int g_pin[32], g_pwm[32];
extern unsigned long g_pulse_us[32];
extern unsigned int g_tone_hz;
inline unsigned long millis() { return g_millis; }
inline void pinMode(uint8_t, uint8_t) {}
inline void digitalWrite(uint8_t p, uint8_t v) { g_pin[p] = v; }
inline void analogWrite(uint8_t p, int v) { g_pwm[p] = v; }
inline void delayMicroseconds(unsigned int) {}
inline unsigned long pulseIn(uint8_t p, uint8_t, unsigned long timeout) {
  unsigned long v = g_pulse_us[p]; return v > timeout ? 0 : v; }
inline void tone(uint8_t, unsigned int hz) { g_tone_hz = hz; }
inline void noTone(uint8_t) { g_tone_hz = 0; }
template <class T> T constrain(T x, T lo, T hi) { return x < lo ? lo : (x > hi ? hi : x); }
struct FakeSerial {
  std::deque<char> in; std::string out;
  void begin(unsigned long) {}
  int available() { return (int)in.size(); }
  int read() { if (in.empty()) return -1; char c = in.front(); in.pop_front(); return (unsigned char)c; }
  void print(const char *s) { out += s; }
  void print(char c) { out += c; }
  void print(int v) { out += std::to_string(v); }
  void print(unsigned char v) { out += std::to_string((int)v); }
};
extern FakeSerial Serial;
