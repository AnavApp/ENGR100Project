// Minimal fake of the Arduino API so the rover sketches can be compiled and
// exercised on a computer. For simulation tests only.
#pragma once
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <string>
#include <deque>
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

class String {
 public:
  std::string s;
  String() {}
  String(const char *c) : s(c) {}
  String(const std::string &x) : s(x) {}
  unsigned int length() const { return (unsigned int)s.size(); }
  char operator[](unsigned int i) const { return i < s.size() ? s[i] : '\0'; }
  bool operator==(const char *c) const { return s == c; }
  void trim() {
    size_t a = s.find_first_not_of(" \t\r\n");
    size_t b = s.find_last_not_of(" \t\r\n");
    s = (a == std::string::npos) ? "" : s.substr(a, b - a + 1);
  }
  int indexOf(char c, unsigned int from = 0) const {
    size_t i = s.find(c, from); return i == std::string::npos ? -1 : (int)i; }
  String substring(unsigned int a) const { return a >= s.size() ? String() : String(s.substr(a)); }
  String substring(unsigned int a, unsigned int b) const { return a >= s.size() ? String() : String(s.substr(a, b - a)); }
  long toInt() const { return atol(s.c_str()); }
  float toFloat() const { return (float)atof(s.c_str()); }
};

struct FakeSerial {
  std::deque<char> in; std::string out;
  void begin(unsigned long) {}
  void setTimeout(unsigned long) {}
  int available() { return (int)in.size(); }
  int read() { if (in.empty()) return -1; char c = in.front(); in.pop_front(); return (unsigned char)c; }
  String readStringUntil(char end) {
    std::string r;
    while (!in.empty()) { char c = in.front(); in.pop_front(); if (c == end) break; r += c; }
    return String(r);
  }
  void println(const char *s) { out += s; out += "\r\n"; }
};
extern FakeSerial Serial;
