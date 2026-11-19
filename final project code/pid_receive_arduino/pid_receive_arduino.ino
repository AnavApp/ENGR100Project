
int topspeed = 255;

#define FORWARD 'w'
#define LEFT 'a'
#define RIGHT 'd'
#define BACK 's'
#define STOP 'x'

// ---------------------------------------------------------------------------
// Added for the supply rover: obstacle sensors, buzzer, command watchdog.
// Messages from the ESP32 (one per line):
//   "left,right,dir"  drive (from the PID)        "STOP"     stop
//   "LOST"            stop + line-lost beep        "ARRIVED"  stop + arrival beep
// ---------------------------------------------------------------------------

// Ultrasonic sensors (team-confirmed pins)
#define TRIG1 A0   // Sensor 1 (forward-left) TRIG
#define ECHO1 A1   // Sensor 1 ECHO
#define TRIG2 A2   // Sensor 2 (forward-right) TRIG
#define ECHO2 A3   // Sensor 2 ECHO

// Passive piezo buzzer: marked + leg to this pin, other leg to GND
#define BUZZER_PIN 12

const int STOP_CM = 15;                  // obstacle at or closer than this: stop
const int CLEAR_CM = 20;                 // must read farther than this to clear
const unsigned long CLEAR_HOLD_MS = 500; // ...for this long before driving again
const unsigned long WATCHDOG_MS = 500;   // no message for this long while moving: stop
const unsigned long SONAR_PERIOD_MS = 30;    // sensors take turns, each every 60 ms
const unsigned long ECHO_TIMEOUT_US = 12000; // about 2 m
const int NO_ECHO_CM = 999;

// Buzzer patterns: pitch (Hz), on time, off time, number of beeps
const unsigned int OBSTACLE_HZ = 2700;   // continuous while an obstacle is in the way
const unsigned int LOST_HZ = 1800;       // 3 x 200 ms
const unsigned int ARRIVED_HZ = 3200;    // 2 x 100 ms

// Extra power for the right side. Its wheels are much stiffer to turn than the
// left (mechanical friction, 2026-11-18), so at the same speed number the right
// side stalls. Whenever the right side is told to move, it gets this much extra
// (0-255 scale). A speed of 0 still means stopped.
//   Right side still lags or starts late  -> raise it (steps of 10-20)
//   Rover veers LEFT on straight tape      -> right side now too fast, lower it
// Set to 0 to turn the boost off once the friction is fixed.
const int RIGHT_BOOST = 0;  // Lab baseline: use the commanded PWM on both sides.

bool carMoving = false;
bool obstacleLatched = false;
bool reverseInhibited = false;
unsigned long clearSinceMs = 0;
unsigned long lastCommandMs = 0;

int sonarCm[2][3];          // last 3 readings for each sensor
uint8_t sonarIdx[2] = {0, 0};
uint8_t nextSensor = 0;
unsigned long lastPingMs = 0;

unsigned int beepHz = 0;
unsigned int beepOnMs = 0;
unsigned int beepOffMs = 0;
uint8_t beepsLeft = 0;
bool beepPhaseOn = false;
unsigned long beepPhaseStartMs = 0;
unsigned int currentToneHz = 0;

void Set_Speed(int Left, int Right)
{
  if (Right > 0) {Right = Right + RIGHT_BOOST;}   // make up for right-side friction
  if (((int)Left)>topspeed) {Left = topspeed;}
  if (((int)Right)>topspeed) {Right = topspeed;}
  
  analogWrite(5,Left);    // Send a speed value (Left = 0-255) to Pin #5 for setting the rotation speed of the two left-side wheels.
  analogWrite(6,Right);   // Send a speed value (Right = 0-255) to Pin #6 for setting the rotation speed of the two right-side wheels.
  carMoving = (Left > 0 || Right > 0);
}

void forward() {
  // Go forward
  digitalWrite(7, HIGH);       // Set Pin #7 to HIGH and set Pin #8 to LOW, making two left-side wheels rotate forward.
  digitalWrite(8, LOW);
  digitalWrite(9, LOW);        // Set Pin #11 to HIGH and set Pin #9 to LOW, making two right-side wheels rotate forward.
  digitalWrite(11, HIGH);
}

void back() {
   // Go backward
  digitalWrite(7, LOW);        // Set Pin #7 to LOW and set Pin #8 to HIGH, making two left-side wheels rotate backward.
  digitalWrite(8, HIGH);
  digitalWrite(9, HIGH);       // Set Pin #11 to LOW and set Pin #9 to HIGH, making two right-side wheels rotate backward.
  digitalWrite(11, LOW);
}

void left() {
  // Turn left
  digitalWrite(7, LOW);        // Set Pin #7 to LOW and set Pin #8 to HIGH, making two left-side wheels rotate backward.
  digitalWrite(8, HIGH);
  digitalWrite(9, LOW);        // Set Pin #11 to HIGH and set Pin #9 to LOW, making two right-side wheels rotate forward.
  digitalWrite(11, HIGH);
}

void right() {
  // Turn right
  digitalWrite(7, HIGH);       // Set Pin #7 to HIGH and set Pin #8 to LOW, making two left-side wheels rotate forward.
  digitalWrite(8, LOW);
  digitalWrite(9, HIGH);       // Set Pin #11 to LOW and set Pin #9 to HIGH, making two right-side wheels rotate backward.
  digitalWrite(11, LOW);
}

void stopcar() {
  // Stop
  analogWrite (5, 0);          // Set the rotation speed of left-side wheels to "0".
  analogWrite (6, 0);          // Set the rotation speed of right-side wheels to "0".
  carMoving = false;
}

// ----------------------------------------------------------- obstacle sensors
int pingCm(uint8_t trigPin, uint8_t echoPin) {
  digitalWrite(trigPin, LOW);
  delayMicroseconds(2);
  digitalWrite(trigPin, HIGH);
  delayMicroseconds(10);
  digitalWrite(trigPin, LOW);
  unsigned long us = pulseIn(echoPin, HIGH, ECHO_TIMEOUT_US);
  if (us == 0) {
    return NO_ECHO_CM;             // nothing in range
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

// Pings one sensor at a time (so they cannot hear each other's echo).
void setTone(unsigned int hz);

void sonarUpdate() {
  if (millis() - lastPingMs < SONAR_PERIOD_MS) {
    return;
  }
  lastPingMs = millis();
  uint8_t s = nextSensor;
  int cm = (s == 0) ? pingCm(TRIG1, ECHO1) : pingCm(TRIG2, ECHO2);
  sonarCm[s][sonarIdx[s]] = cm;
  if (cm <= STOP_CM) {
    stopcar();
    obstacleLatched = true;
    reverseInhibited = true;
    clearSinceMs = 0;
    setTone(OBSTACLE_HZ);
  }
  sonarIdx[s] = (sonarIdx[s] + 1) % 3;
  nextSensor = 1 - s;
}

// Nearest distance seen by either sensor, using the median of each sensor's
// last 3 readings to confirm clearance after a stop.
int nearestCm() {
  int d1 = median3(sonarCm[0][0], sonarCm[0][1], sonarCm[0][2]);
  int d2 = median3(sonarCm[1][0], sonarCm[1][1], sonarCm[1][2]);
  return d1 < d2 ? d1 : d2;
}

// Stops and buzzes when something is too close. Drive commands are ignored
// until the path has been clear for CLEAR_HOLD_MS; after that the rover only
// moves again when the laptop sends a new drive command, which it only does
// when it can see the tape.
void obstacleUpdate() {
  if (!obstacleLatched) {
    return;
  }
  int cm = nearestCm();
  if (cm > CLEAR_CM) {
    if (clearSinceMs == 0) {
      clearSinceMs = millis();
    } else if (millis() - clearSinceMs >= CLEAR_HOLD_MS) {
      obstacleLatched = false;
    }
  } else {
    clearSinceMs = 0;
  }
}

// ------------------------------------------------------------------- buzzer
// Passive buzzer: needs tone(). On the ATmega328P tone() uses Timer2, which
// only affects PWM on pins 3 and 11; pin 11 is a plain on/off direction pin
// here, and the motor speed pins 5 and 6 are not affected.
void setTone(unsigned int hz) {
  if (hz == currentToneHz) {
    return;
  }
  if (hz == 0) {
    noTone(BUZZER_PIN);
  } else {
    tone(BUZZER_PIN, hz);
  }
  currentToneHz = hz;
}

void beep(unsigned int hz, unsigned int onMs, unsigned int offMs, uint8_t count) {
  beepHz = hz;
  beepOnMs = onMs;
  beepOffMs = offMs;
  beepsLeft = count;
  beepPhaseOn = true;
  beepPhaseStartMs = millis();
}

void buzzerUpdate() {
  if (beepsLeft > 0) {
    unsigned long phaseLen = beepPhaseOn ? beepOnMs : beepOffMs;
    if (millis() - beepPhaseStartMs >= phaseLen) {
      beepPhaseStartMs = millis();
      if (beepPhaseOn) {
        beepPhaseOn = false;
        beepsLeft--;
      } else {
        beepPhaseOn = true;
      }
    }
  }
  if (obstacleLatched) {
    setTone(OBSTACLE_HZ);          // obstacle tone wins over other beeps
  } else if (beepsLeft > 0 && beepPhaseOn) {
    setTone(beepHz);
  } else {
    setTone(0);
  }
}

// ----------------------------------------------------------------- watchdog
// If messages stop arriving while the wheels are turning (Wi-Fi drop, laptop
// crash), stop. The laptop sends a message every camera frame.
void watchdogUpdate() {
  if (carMoving && millis() - lastCommandMs > WATCHDOG_MS) {
    stopcar();
  }
}

void setup() {
  // Put your setup code here, to run once:
  pinMode (5, OUTPUT);     // Pins #5, 7, 8 are used for controlling the two left-side wheels.
  pinMode (7, OUTPUT);
  pinMode (8, OUTPUT);

  pinMode (6, OUTPUT);    // Pins #6, 9, 11 are used for controlling the two right-side wheels
  pinMode (9, OUTPUT);
  pinMode (11, OUTPUT);

  Serial.begin(115200);

  stopcar();

  // Obstacle sensors and buzzer
  pinMode(TRIG1, OUTPUT);  // Sensor 1 TRIG
  pinMode(ECHO1, INPUT);   // Sensor 1 ECHO
  pinMode(TRIG2, OUTPUT);  // Sensor 2 TRIG
  pinMode(ECHO2, INPUT);   // Sensor 2 ECHO
  digitalWrite(TRIG1, LOW);
  digitalWrite(TRIG2, LOW);
  for (int s = 0; s < 2; s++) {
    for (int i = 0; i < 3; i++) {
      sonarCm[s][i] = NO_ECHO_CM;   // start "far" so power-on cannot trigger a stop
    }
  }
  pinMode(BUZZER_PIN, OUTPUT);
  lastCommandMs = millis();
}

void process_direction(char direction) {
  switch(direction) {
    case FORWARD: {
      forward();
      break;      
    }

    case LEFT: {
      forward();
      break;
    }

    case RIGHT: {
      forward();
      break;
    }

    case BACK: {
      back();
      break;
    }

    case STOP: {
      stopcar();
      break;
    }
  }
}

void processCommand(String pid_command) {
  pid_command.trim();
  if (pid_command.length() == 0) {
    return;
  }

  // If STOP received, then stop the car motors
  if (pid_command == "STOP") {
    stopcar();
    lastCommandMs = millis();
    return;
  }

  // Tape lost: stop and beep. The laptop keeps sending STOP until it sees the tape again.
  if (pid_command == "LOST") {
    stopcar();
    beep(LOST_HZ, 200, 200, 3);
    lastCommandMs = millis();
    return;
  }

  // Destination reached: stop and beep.
  if (pid_command == "ARRIVED") {
    stopcar();
    beep(ARRIVED_HZ, 100, 100, 2);
    lastCommandMs = millis();
    return;
  }

  // Parse into left/right speeds and direction
  int firstCommaIndex = pid_command.indexOf(',');
  int secondCommaIndex = pid_command.indexOf(',', firstCommaIndex + 1);

  // Process both motor direction and speed
  if (firstCommaIndex > 0 && secondCommaIndex > firstCommaIndex) {
    int leftSpeed = pid_command.substring(0, firstCommaIndex).toInt();
    int rightSpeed = pid_command.substring(firstCommaIndex + 1).toInt();
    char direction = pid_command.substring(secondCommaIndex + 1)[0];
    lastCommandMs = millis();

    // Something in the way: ignore drive commands until it has cleared
    if (obstacleLatched || (direction == BACK && reverseInhibited)) {
      stopcar();
      return;
    }

    if (direction != FORWARD && direction != LEFT && direction != RIGHT && direction != BACK) {
      stopcar();
      return;
    }
    if (direction != BACK && (leftSpeed > 0 || rightSpeed > 0)) {
      reverseInhibited = false;
    }

    // Process motor direction
    process_direction(direction);
    Set_Speed(leftSpeed, rightSpeed);
  } else {
    // Unreadable message (for example ESP32 start-up text): stop to be safe
    stopcar();
  }
}

void loop() {
  sonarUpdate();
  obstacleUpdate();
  watchdogUpdate();

  // Read a bounded number of bytes per pass. A partial command or a busy
  // serial link must not block sonar, the buzzer, or the watchdog.
  static char message[48];
  static uint8_t length = 0;
  static bool tooLong = false;
  for (uint8_t i = 0; i < sizeof(message) && Serial.available(); i++) {
    char ch = Serial.read();
    if (ch == '\n') {
      if (!tooLong) {
        message[length] = '\0';
        processCommand(String(message));
      }
      length = 0;
      tooLong = false;
    } else if (length < sizeof(message) - 1) {
      message[length++] = ch;
    } else {
      tooLong = true;
      stopcar();
    }
  }
  buzzerUpdate();
}
