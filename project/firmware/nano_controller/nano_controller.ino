// nano_controller.ino - motor control and safety guard for the supply rover.
//
// Board: classic Arduino Nano / ATmega328P clone (Tools > Processor >
// "ATmega328P (Old Bootloader)" if uploads fail with "not in sync").
//
// Design: docs/lld/security/nano-safety-controller.md
// Protocol: docs/lld/models/protocol-messages.md
//
// The Nano trusts nothing above it. It stops the motors on its own when:
//   - no valid command arrives for WATCHDOG_MS
//   - either ultrasonic sensor reads closer than STOP_CM (latched until RESUME)
//   - a line cannot be parsed or is too long
//
// Commands in (one per line, '\n' ends a line, '\r' ignored):
//   M,<left>,<right>   signed speed per side, -255..255
//   STOP | HB | RESUME | BEEP,<1-4>
// Events out:
//   D,<cm1>,<cm2>   EV,OBSTACLE,<sensor>,<cm>   EV,CLEAR
//   EV,WATCHDOG     EV,BADCMD                   EV,BOOT
//
// Wiring note: D0/D1 are shared with USB. Unplug the ESP32 TX -> Nano RX wire
// while uploading to the Nano.

#include <Arduino.h>
#include <stdlib.h>
#include <string.h>

// ---------------------------------------------------------------- pins
// Motor pins: unchanged from the lab sketches (verify after any rewiring).
const uint8_t PIN_L_PWM = 5;
const uint8_t PIN_R_PWM = 6;
const uint8_t PIN_L_A = 7;   // left forward:  D7 HIGH, D8 LOW
const uint8_t PIN_L_B = 8;
const uint8_t PIN_R_A = 9;   // right forward: D9 LOW,  D11 HIGH
const uint8_t PIN_R_B = 11;

// Ultrasonic sensors (team-confirmed pins).
const uint8_t PIN_TRIG1 = A0;  // sensor 1, angled forward-left
const uint8_t PIN_ECHO1 = A1;
const uint8_t PIN_TRIG2 = A2;  // sensor 2, angled forward-right
const uint8_t PIN_ECHO2 = A3;

// Passive piezo buzzer: marked + leg to this pin, other leg to GND.
const uint8_t PIN_BUZZER = 12;

// ----------------------------------------------------------- constants
const unsigned long BAUD = 115200;
const unsigned long WATCHDOG_MS = 300;
const int STOP_CM = 15;    // lower toward 5 cm only after measured stop tests
const int CLEAR_CM = 20;   // must be above STOP_CM
const unsigned long SONAR_PERIOD_MS = 30;    // sensors alternate: each every 60 ms
const unsigned long ECHO_TIMEOUT_US = 12000; // about 2 m
const unsigned long REPORT_PERIOD_MS = 100;
const uint8_t MAX_LINE = 32;
const int MAX_PWM = 255;
const int NO_ECHO_CM = 999;
const unsigned int OBSTACLE_HZ = 2700;

// =============================================================== types
// Defined before any function: the Arduino IDE inserts auto-generated
// prototypes above the first function, and they need these types.
struct Pattern {
  unsigned int hz;
  unsigned int onMs;
  unsigned int offMs;
  uint8_t repeats;
};

enum LineStatus { LINE_PENDING, LINE_READY, LINE_OVERFLOW };
enum CmdType { CMD_MOVE, CMD_STOP, CMD_HB, CMD_BEEP, CMD_RESUME, CMD_INVALID };

struct Command {
  CmdType type;
  int left;
  int right;
  uint8_t pattern;
};

// ============================================================== motors
int curLeft = 0;
int curRight = 0;

void setSide(uint8_t pwmPin, uint8_t pinA, uint8_t pinB, int speed, bool rightSide) {
  bool fwd = speed >= 0;
  // The right side's direction pins are wired the opposite way round.
  bool aHigh = rightSide ? !fwd : fwd;
  digitalWrite(pinA, aHigh ? HIGH : LOW);
  digitalWrite(pinB, aHigh ? LOW : HIGH);
  analogWrite(pwmPin, abs(speed));
}

void motorsStop() {
  analogWrite(PIN_L_PWM, 0);
  analogWrite(PIN_R_PWM, 0);
  curLeft = 0;
  curRight = 0;
}

void motorsSet(int left, int right) {
  left = constrain(left, -MAX_PWM, MAX_PWM);
  right = constrain(right, -MAX_PWM, MAX_PWM);
  setSide(PIN_L_PWM, PIN_L_A, PIN_L_B, left, false);
  setSide(PIN_R_PWM, PIN_R_A, PIN_R_B, right, true);
  curLeft = left;
  curRight = right;
}

bool motorsMoving() {
  return curLeft != 0 || curRight != 0;
}

void motorsInit() {
  pinMode(PIN_L_PWM, OUTPUT);
  pinMode(PIN_R_PWM, OUTPUT);
  pinMode(PIN_L_A, OUTPUT);
  pinMode(PIN_L_B, OUTPUT);
  pinMode(PIN_R_A, OUTPUT);
  pinMode(PIN_R_B, OUTPUT);
  motorsStop();
}

// =============================================================== sonar
// Two sensors take turns so one cannot hear the other's echo.
// Each keeps its last 3 readings; the median filters out single glitches.
int ring[2][3];
uint8_t ringIdx[2] = {0, 0};
uint8_t nextSensor = 0;          // 0 = sensor 1, 1 = sensor 2
unsigned long lastPingMs = 0;

void sonarInit() {
  pinMode(PIN_TRIG1, OUTPUT);  // Sensor 1 TRIG
  pinMode(PIN_ECHO1, INPUT);   // Sensor 1 ECHO
  pinMode(PIN_TRIG2, OUTPUT);  // Sensor 2 TRIG
  pinMode(PIN_ECHO2, INPUT);   // Sensor 2 ECHO
  digitalWrite(PIN_TRIG1, LOW);
  digitalWrite(PIN_TRIG2, LOW);
  for (uint8_t s = 0; s < 2; s++) {
    for (uint8_t i = 0; i < 3; i++) {
      ring[s][i] = NO_ECHO_CM;   // start "far" so boot cannot latch
    }
  }
}

int sonarPingCm(uint8_t trigPin, uint8_t echoPin) {
  digitalWrite(trigPin, LOW);
  delayMicroseconds(2);
  digitalWrite(trigPin, HIGH);
  delayMicroseconds(10);
  digitalWrite(trigPin, LOW);
  unsigned long us = pulseIn(echoPin, HIGH, ECHO_TIMEOUT_US);
  if (us == 0) {
    return NO_ECHO_CM;          // nothing within range
  }
  return (int)(us / 58UL);
}

int median3(int a, int b, int c) {
  int t;
  if (a > b) { t = a; a = b; b = t; }
  if (b > c) { t = b; b = c; c = t; }
  if (a > b) { t = a; a = b; b = t; }
  return b;
}

void sonarUpdate(unsigned long now) {
  if (now - lastPingMs < SONAR_PERIOD_MS) {
    return;
  }
  lastPingMs = now;
  uint8_t s = nextSensor;
  int cm = (s == 0) ? sonarPingCm(PIN_TRIG1, PIN_ECHO1)
                    : sonarPingCm(PIN_TRIG2, PIN_ECHO2);
  ring[s][ringIdx[s]] = cm;
  ringIdx[s] = (ringIdx[s] + 1) % 3;
  nextSensor = 1 - s;
}

// sensor is 1 or 2
int sonarDistanceCm(uint8_t sensor) {
  uint8_t s = sensor - 1;
  return median3(ring[s][0], ring[s][1], ring[s][2]);
}

int sonarNearest(uint8_t *sensorOut) {
  int d1 = sonarDistanceCm(1);
  int d2 = sonarDistanceCm(2);
  if (d2 < d1) {
    *sensorOut = 2;
    return d2;
  }
  *sensorOut = 1;
  return d1;
}

// ============================================================== buzzer
// Passive piezo: needs a square wave from tone(). tone() uses Timer2 on the
// ATmega328P, which only affects PWM on D3/D11; D11 is a plain digital pin
// here and motor PWM (D5/D6, Timer0) is unaffected.
// Index = pattern id from BEEP,<n>. Id 1 here is a short test beep; the
// continuous obstacle tone is driven by the latch, not by BEEP,1.
const Pattern PATTERNS[5] = {
  {0, 0, 0, 0},          // 0 unused
  {OBSTACLE_HZ, 500, 0, 1},  // 1 OBSTACLE (test beep)
  {1800, 200, 200, 3},   // 2 LINE_LOST
  {3200, 100, 100, 2},   // 3 ARRIVED
  {900, 600, 300, 3},    // 4 FAULT
};

bool continuousOn = false;
uint8_t activePattern = 0;
uint8_t remaining = 0;
bool phaseOn = false;
unsigned long phaseStartMs = 0;
unsigned int currentHz = 0;

void buzzerSet(unsigned int hz) {
  if (hz == currentHz) {
    return;
  }
  if (hz == 0) {
    noTone(PIN_BUZZER);
  } else {
    tone(PIN_BUZZER, hz);
  }
  currentHz = hz;
}

void buzzerInit() {
  pinMode(PIN_BUZZER, OUTPUT);
  digitalWrite(PIN_BUZZER, LOW);
}

void buzzerStart(uint8_t pattern) {
  if (pattern < 1 || pattern > 4) {
    return;
  }
  activePattern = pattern;
  remaining = PATTERNS[pattern].repeats;
  phaseOn = true;
  phaseStartMs = millis();
}

void buzzerContinuous(bool on) {
  continuousOn = on;
}

void buzzerUpdate(unsigned long now) {
  if (activePattern != 0) {
    const Pattern &p = PATTERNS[activePattern];
    unsigned long phaseLen = phaseOn ? p.onMs : p.offMs;
    if (now - phaseStartMs >= phaseLen) {
      phaseStartMs = now;
      if (phaseOn) {
        phaseOn = false;
        remaining--;
        if (remaining == 0) {
          activePattern = 0;
        }
      } else {
        phaseOn = true;
      }
    }
  }

  unsigned int want = 0;
  if (continuousOn) {
    want = OBSTACLE_HZ;            // obstacle tone wins over patterns
  } else if (activePattern != 0 && phaseOn) {
    want = PATTERNS[activePattern].hz;
  }
  buzzerSet(want);
}

// ============================================================ protocol
char lineBuf[MAX_LINE + 1];
uint8_t lineLen = 0;
bool lineOverflow = false;

// Collects characters without blocking. Returns LINE_READY with lineBuf
// holding a complete line, or LINE_OVERFLOW if the line was too long.
LineStatus readLine() {
  while (Serial.available() > 0) {
    char c = (char)Serial.read();
    if (c == '\r') {
      continue;
    }
    if (c == '\n') {
      bool wasOverflow = lineOverflow;
      lineBuf[lineLen] = '\0';
      lineLen = 0;
      lineOverflow = false;
      return wasOverflow ? LINE_OVERFLOW : LINE_READY;
    }
    if (lineOverflow) {
      continue;                     // discard the rest of a too-long line
    }
    if (lineLen >= MAX_LINE) {
      lineOverflow = true;
      continue;
    }
    lineBuf[lineLen++] = c;
  }
  return LINE_PENDING;
}

// Parses an integer that must start with a digit or '-' and lie in [lo, hi].
bool parseIntField(const char *s, char **end, long lo, long hi, long *out) {
  if (!((*s >= '0' && *s <= '9') || *s == '-')) {
    return false;
  }
  long v = strtol(s, end, 10);
  if (*end == s || v < lo || v > hi) {
    return false;
  }
  *out = v;
  return true;
}

Command parseCommand(const char *line) {
  Command c = {CMD_INVALID, 0, 0, 0};
  if (strcmp(line, "STOP") == 0) {
    c.type = CMD_STOP;
  } else if (strcmp(line, "HB") == 0) {
    c.type = CMD_HB;
  } else if (strcmp(line, "RESUME") == 0) {
    c.type = CMD_RESUME;
  } else if (strncmp(line, "M,", 2) == 0) {
    char *end;
    long l, r;
    if (!parseIntField(line + 2, &end, -MAX_PWM, MAX_PWM, &l) || *end != ',') {
      return c;
    }
    const char *p = end + 1;
    if (!parseIntField(p, &end, -MAX_PWM, MAX_PWM, &r) || *end != '\0') {
      return c;
    }
    c.type = CMD_MOVE;
    c.left = (int)l;
    c.right = (int)r;
  } else if (strncmp(line, "BEEP,", 5) == 0) {
    const char *p = line + 5;
    if (p[0] >= '1' && p[0] <= '4' && p[1] == '\0') {
      c.type = CMD_BEEP;
      c.pattern = (uint8_t)(p[0] - '0');
    }
  }
  return c;
}

void sendEvent(const char *text) {
  Serial.print(text);
  Serial.print('\n');
}

void sendObstacle(uint8_t sensor, int cm) {
  Serial.print("EV,OBSTACLE,");
  Serial.print(sensor);
  Serial.print(',');
  Serial.print(cm);
  Serial.print('\n');
}

void sendDistance() {
  Serial.print("D,");
  Serial.print(sonarDistanceCm(1));
  Serial.print(',');
  Serial.print(sonarDistanceCm(2));
  Serial.print('\n');
}

// ============================================================== safety
bool latched = false;            // obstacle latch: motors stay off until RESUME
bool clearReported = false;      // EV,CLEAR already sent for this latch
unsigned long lastValidCmdMs = 0;
bool watchdogTripped = false;

void handleCommand(const Command &cmd, unsigned long now) {
  if (cmd.type == CMD_INVALID) {
    motorsStop();                // invalid input never feeds the watchdog
    sendEvent("EV,BADCMD");
    return;
  }

  lastValidCmdMs = now;
  watchdogTripped = false;

  switch (cmd.type) {
    case CMD_MOVE:
      if (latched) {
        motorsStop();
      } else {
        motorsSet(cmd.left, cmd.right);
      }
      break;

    case CMD_STOP:
      motorsStop();
      break;

    case CMD_HB:
      break;

    case CMD_BEEP:
      buzzerStart(cmd.pattern);
      break;

    case CMD_RESUME: {
      uint8_t sensor;
      int cm = sonarNearest(&sensor);
      if (!latched) {
        sendEvent("EV,CLEAR");   // nothing to clear; confirm anyway
      } else if (cm > CLEAR_CM) {
        latched = false;
        clearReported = false;
        buzzerContinuous(false);
        sendEvent("EV,CLEAR");
      } else {
        sendObstacle(sensor, cm); // still blocked: latch stays
      }
      break;
    }

    default:
      break;
  }
}

void safetyUpdate(unsigned long now) {
  uint8_t sensor;
  int cm = sonarNearest(&sensor);

  if (!latched && cm < STOP_CM) {
    motorsStop();
    latched = true;
    clearReported = false;
    buzzerContinuous(true);
    sendObstacle(sensor, cm);
  } else if (latched && !clearReported && cm > CLEAR_CM) {
    clearReported = true;          // path clear; latch holds until RESUME
    buzzerContinuous(false);
    sendEvent("EV,CLEAR");
  } else if (latched && clearReported && cm < STOP_CM) {
    clearReported = false;         // obstacle came back before RESUME
    buzzerContinuous(true);
    sendObstacle(sensor, cm);
  }

  if (now - lastValidCmdMs > WATCHDOG_MS) {
    if (motorsMoving()) {
      motorsStop();
    }
    if (!watchdogTripped) {
      watchdogTripped = true;
      sendEvent("EV,WATCHDOG");
    }
  }
}

// ================================================================ main
unsigned long lastReportMs = 0;

void setup() {
  motorsInit();                  // motors off before anything else
  sonarInit();
  buzzerInit();
  Serial.begin(BAUD);
  lastValidCmdMs = millis();
  watchdogTripped = true;        // no EV,WATCHDOG at boot; motors are not moving
  sendEvent("EV,BOOT");
}

void loop() {
  unsigned long now = millis();

  LineStatus st;
  while ((st = readLine()) != LINE_PENDING) {
    if (st == LINE_OVERFLOW) {
      handleCommand(Command{CMD_INVALID, 0, 0, 0}, now);
    } else if (lineBuf[0] != '\0') {   // blank lines are ignored
      handleCommand(parseCommand(lineBuf), now);
    }
  }

  sonarUpdate(now);
  now = millis();                // pulseIn may have taken a few ms
  safetyUpdate(now);
  buzzerUpdate(now);

  if (now - lastReportMs >= REPORT_PERIOD_MS) {
    lastReportMs = now;
    sendDistance();
  }
}
