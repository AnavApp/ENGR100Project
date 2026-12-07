
int topspeed = 255;

#define FORWARD 'w'
#define LEFT 'a'
#define RIGHT 'd'
#define BACK 's'
#define STOP 'x'

// ---------------------------------------------------------------------------
// v2 (2026-12-03): obstacle stop with the two ultrasonic sensors.
// Everything else is the Lab 6 sketch unchanged.
// If either sensor reads STOP_CM or closer, the motors stop and the buzzer
// sounds. Drive commands are ignored until both sensors have read farther than
// CLEAR_CM for CLEAR_HOLD_MS; then the next command from the ESP32 drives again.
// ---------------------------------------------------------------------------
#define TRIG1 A0   // Sensor 1 (forward-left) TRIG
#define ECHO1 A1   // Sensor 1 ECHO
#define TRIG2 A2   // Sensor 2 (forward-right) TRIG
#define ECHO2 A3   // Sensor 2 ECHO
#define BUZZER_PIN 12   // passive buzzer: + leg here, other leg to GND

const int STOP_CM = 5;                   // obstacle at or closer than this: stop (2026-12-07: was 15)
const int CLEAR_CM = 10;                 // must read farther than this to clear (was 20; kept 5 cm above STOP_CM)
const unsigned long CLEAR_HOLD_MS = 500; // ...for this long before driving again
const unsigned long SONAR_PERIOD_MS = 30;    // sensors take turns, each every 60 ms
const unsigned long ECHO_TIMEOUT_US = 12000; // about 2 m
const int NO_ECHO_CM = 999;
const unsigned int OBSTACLE_HZ = 2700;   // buzzer pitch while blocked

// Wi-Fi safety stop (v2): the laptop sends a command every camera frame
// (about every 50 ms). If nothing arrives for this long while the wheels are
// turning (Wi-Fi dropped, laptop froze), stop. The next command drives again.
const unsigned long WATCHDOG_MS = 500;
bool carMoving = false;
unsigned long lastCommandMs = 0;

// Straight start (v2): for a short time after the rover starts moving, both
// sides get the same speed (the average of the PID's left and right), so it
// rolls straight instead of swinging. The PID keeps running underneath, so
// the steering that follows is based on fresh camera readings.
// Triggered by: the Nano powering on, the laptop program (re)starting (the
// ESP32 sends text such as "Client Disconnected." or its start-up messages),
// and an obstacle clearing. NOT by a tape-loss STOP, so it does not drive
// straight off a bend after finding the tape again.
const unsigned long START_STRAIGHT_MS = 250;     // new run
const unsigned long OBSTACLE_STRAIGHT_MS = 250;  // after an obstacle clears

bool straightPending = true;        // true at power-on
unsigned long straightForMs = START_STRAIGHT_MS;
bool straightActive = false;
unsigned long straightStartMs = 0;

bool obstacleLatched = false;
unsigned long clearSinceMs = 0;
int sonarCm[2][3];          // last 3 readings for each sensor
uint8_t sonarIdx[2] = {0, 0};
uint8_t nextSensor = 0;
unsigned long lastPingMs = 0;

void Set_Speed(int Left, int Right)
{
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
// A single close reading stops the rover right away.
void sonarUpdate() {
  if (millis() - lastPingMs < SONAR_PERIOD_MS) {
    return;
  }
  lastPingMs = millis();
  uint8_t s = nextSensor;
  int cm = (s == 0) ? pingCm(TRIG1, ECHO1) : pingCm(TRIG2, ECHO2);
  sonarCm[s][sonarIdx[s]] = cm;
  sonarIdx[s] = (sonarIdx[s] + 1) % 3;
  nextSensor = 1 - s;
  if (cm <= STOP_CM) {
    stopcar();
    obstacleLatched = true;
    clearSinceMs = 0;
    straightActive = false;
    tone(BUZZER_PIN, OBSTACLE_HZ);
  }
}

// Clearing uses the median of each sensor's last 3 readings, so one stray
// far reading cannot restart the rover.
void obstacleUpdate() {
  if (!obstacleLatched) {
    return;
  }
  int d1 = median3(sonarCm[0][0], sonarCm[0][1], sonarCm[0][2]);
  int d2 = median3(sonarCm[1][0], sonarCm[1][1], sonarCm[1][2]);
  if (d1 > CLEAR_CM && d2 > CLEAR_CM) {
    if (clearSinceMs == 0) {
      clearSinceMs = millis();
    } else if (millis() - clearSinceMs >= CLEAR_HOLD_MS) {
      obstacleLatched = false;
      noTone(BUZZER_PIN);
      // Don't resume the old move: wait for a new command, then go straight first
      straightPending = true;
      straightForMs = OBSTACLE_STRAIGHT_MS;
      straightActive = false;
    }
  } else {
    clearSinceMs = 0;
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

  // v2: obstacle sensors and buzzer
  pinMode(TRIG1, OUTPUT);
  pinMode(ECHO1, INPUT);
  pinMode(TRIG2, OUTPUT);
  pinMode(ECHO2, INPUT);
  digitalWrite(TRIG1, LOW);
  digitalWrite(TRIG2, LOW);
  for (int s = 0; s < 2; s++) {
    for (int i = 0; i < 3; i++) {
      sonarCm[s][i] = NO_ECHO_CM;   // start "far" so power-on cannot trigger a stop
    }
  }
  pinMode(BUZZER_PIN, OUTPUT);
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

void loop() {
  // Put your main code here, to run repeatedly:
  sonarUpdate();      // v2: check the obstacle sensors every pass
  obstacleUpdate();
  if (carMoving && millis() - lastCommandMs > WATCHDOG_MS) {
    stopcar();        // v2: no messages for 0.5 s while moving -> Wi-Fi safety stop
  }

  // v2: one command per pass (lab: while), so the sensors are never starved
  if (Serial.available()) {
    String pid_command = Serial.readStringUntil('\n');
    lastCommandMs = millis();   // v2: any message from the ESP32 resets the safety timer
    pid_command.trim(); // Remove "\n" endline character

    // If STOP received, then stop the car motors
    if (pid_command == "STOP") {
      stopcar();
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

      // v2: something in the way -> ignore drive commands until it clears
      if (obstacleLatched) {
        stopcar();
        return;
      }

      // v2: straight start. The first drive command starts the timer.
      if (straightPending) {
        straightPending = false;
        straightActive = true;
        straightStartMs = millis();
      }
      if (straightActive) {
        if (millis() - straightStartMs < straightForMs) {
          int avg = (leftSpeed + rightSpeed) / 2;
          leftSpeed = avg;
          rightSpeed = avg;
          direction = FORWARD;
        } else {
          straightActive = false;
        }
      }

      // Process motor direction
      process_direction(direction);
      Set_Speed(leftSpeed, rightSpeed);
    } else if (pid_command.length() > 0) {
      // v2: text that isn't a command ("Client Disconnected.", ESP32 start-up
      // messages) means the laptop or ESP32 restarted: stop, and go straight
      // first when driving starts again.
      stopcar();
      straightPending = true;
      straightForMs = START_STRAIGHT_MS;
      straightActive = false;
    }
  }
}
