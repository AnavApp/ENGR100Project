#include "esp_camera.h"
#include <WiFi.h>
#include "soc/soc.h"            // for turning off the brownout reset
#include "soc/rtc_cntl_reg.h"

// Power workarounds (2026-11-18): this camera froze/restarted mid-run while the
// motors were running, most likely from voltage dips on the shared Nano 5 V rail.
// No power bank or spare wiring was available, so reduce the camera's current
// spikes and stop it from restarting on short dips. Set either to 0 to undo.
#define DISABLE_BROWNOUT_RESET 1   // ride through short voltage dips instead of restarting
#define LOWER_WIFI_TX_POWER 1      // smaller current spikes when transmitting

// Select camera model
#define CAMERA_MODEL_AI_THINKER // Has PSRAM
#include "camera_pins.h"
#define port 5005

// Wi-Fi name and password live in secrets.h in this folder.
#include "secrets.h"
const char *ssid_STA = WIFI_SSID;
const char *password_STA = WIFI_PASSWORD;

IPAddress local_IP(192, 168, 50, 227); // Set the IP address of ESP32 itself
IPAddress gateway(192, 168, 50, 1); // Gateway for this device is the AP/Object Detection ESP32's IP Address
IPAddress subnet(255, 255, 255, 0);

WiFiServer server(port);

void startCameraServer();

// define PID control constants
#define K_P 0.75
#define K_I 0.00
#define K_D 0.10
#define BASE_SPEED 100
#define TOP_SPEED 255
#define INFLECTION_POINT 30.0

void cameraServerSetup() {
  camera_config_t config = {};
  config.ledc_channel = LEDC_CHANNEL_0;
  config.ledc_timer = LEDC_TIMER_0;
  config.pin_d0 = Y2_GPIO_NUM;
  config.pin_d1 = Y3_GPIO_NUM;
  config.pin_d2 = Y4_GPIO_NUM;
  config.pin_d3 = Y5_GPIO_NUM;
  config.pin_d4 = Y6_GPIO_NUM;
  config.pin_d5 = Y7_GPIO_NUM;
  config.pin_d6 = Y8_GPIO_NUM;
  config.pin_d7 = Y9_GPIO_NUM;
  config.pin_xclk = XCLK_GPIO_NUM;
  config.pin_pclk = PCLK_GPIO_NUM;
  config.pin_vsync = VSYNC_GPIO_NUM;
  config.pin_href = HREF_GPIO_NUM;
  config.pin_sscb_sda = SIOD_GPIO_NUM;
  config.pin_sscb_scl = SIOC_GPIO_NUM;
  config.pin_pwdn = PWDN_GPIO_NUM;
  config.pin_reset = RESET_GPIO_NUM;
  config.xclk_freq_hz = 20000000;
  config.pixel_format = PIXFORMAT_JPEG;

  // Use QVGA resolution for higher frame rate and lower memory usage
  config.frame_size = FRAMESIZE_QVGA;
  config.jpeg_quality = 12;
  config.fb_count = 1;
  config.grab_mode = CAMERA_GRAB_WHEN_EMPTY;

  // Use PSRAM if available
  if (psramFound()) {
    config.fb_location = CAMERA_FB_IN_PSRAM;
  }
  else {
    config.fb_location = CAMERA_FB_IN_DRAM;
  }

  // Camera init
  esp_err_t err = esp_camera_init(&config);
  if (err != ESP_OK) {
    Serial.printf("Camera init failed with error 0x%x\n", err);
    return;
  }
  Serial.println("Camera initialized successfully.");

  // Drop down frame size for higher initial frame rate
  sensor_t * s = esp_camera_sensor_get();
  s->set_framesize(s, FRAMESIZE_QVGA);
  s->set_vflip(s, 0);        // 1-Upside down, 0-No operation
  s->set_hmirror(s, 0);      // 1-Reverse left and right, 0-No operation
}

void WiFiSetup() {
  Serial.println("Connecting as station with static IP...");
  WiFi.disconnect();
  WiFi.mode(WIFI_STA);
  Serial.println(WiFi.config(local_IP, gateway, subnet) ? "Ready" : "Failed!");
  WiFi.begin(ssid_STA, password_STA);

  Serial.print("Connecting to WiFi");
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }
  Serial.println("");
  Serial.println("WiFi connected.");

  Serial.print("Station IP address = ");
  Serial.println(WiFi.localIP());

  Serial.print("MAC address = ");
  Serial.println(WiFi.macAddress());

  server.begin(port);
  WiFi.setAutoReconnect(true);

#if LOWER_WIFI_TX_POWER
  WiFi.setTxPower(WIFI_POWER_15dBm);  // default is 19.5 dBm; the router is in the same room
#endif
}

// PID memory. Kept outside pid_control() so it can be cleared whenever the
// rover stops; otherwise the first error after a stop makes a big D-term kick.
float integral = 0;
float lastError = 0;

void reset_pid() {
  integral = 0;
  lastError = 0;
}

// True if s is a plain decimal number like "12.50" or "-3.1" (what follow_line.py sends).
bool is_number(const String &s) {
  int start = (s.length() > 0 && s[0] == '-') ? 1 : 0;
  bool sawDigit = false;
  bool sawDot = false;
  for (int i = start; i < (int)s.length(); i++) {
    char c = s[i];
    if (c >= '0' && c <= '9') {
      sawDigit = true;
    } else if (c == '.' && !sawDot) {
      sawDot = true;
    } else {
      return false;
    }
  }
  return sawDigit;
}

float pid_control(float error, float dt) {

  // TODO: compute error integral (error accumulation scaled by time)
  integral += error * dt;

  // TODO: compute error derivative (derivative approximation)
  float derivative = (error - lastError) / dt;

  // TODO: compute output (sum of scaled P, I, D error values)
  float output = K_P * error + K_I * integral + K_D * derivative;

  // keep last value, return computed output
  lastError = error;
  return output;
}

char determine_direction(float cte) {
  if (cte >= INFLECTION_POINT) {
    return 'a'; // turn left
  }

  else if (cte <= -INFLECTION_POINT) {
    return 'd'; // turn right
  }

  else {
    return 'w'; // go forward
  }
}

void setup() {
#if DISABLE_BROWNOUT_RESET
  WRITE_PERI_REG(RTC_CNTL_BROWN_OUT_REG, 0);  // must be first: turn off the brownout reset
#endif
  // Put your setup code here, to run once:
  Serial.begin(115200);

  // Initialize camera BEFORE WiFi
  cameraServerSetup();

  // Connect to WiFi after camera memory has been allocated
  WiFiSetup();

  // Start camera stream after WiFi is connected
  Serial.println("Starting camera server...");
  startCameraServer();
  Serial.println("Camera server started.");
}

// The baseline follower holds the last wheel pair during a brief tape dropout.
// Retracing reverses that same pair for the elapsed time since the last sighting.
const unsigned long MAX_RETRACE_MS = 350;
const unsigned long HOLD_FRESH_MS = 200;
unsigned long lastTapeMs = 0;
unsigned long lastMotionMs = 0;
unsigned long reverseStartedMs = 0;
unsigned long reverseDurationMs = 0;
bool canHold = false;
bool holding = false;
String heldLeft, heldRight, heldDirection;

void stop_motion(const String &command) {
  Serial.println(command);
  reset_pid();
  canHold = false;
  holding = false;
  reverseDurationMs = 0;
}

void loop() {
  // Put your main code here, to run repeatedly:
  WiFiClient client = server.available();           // Listen for incoming clients
  if (client) {                                     // If you get a client,
    char message[32];
    size_t length = 0;
    bool overflow = false;
    while (client.connected()) {                    // Loop while the client's connected
      if (reverseDurationMs && millis() - reverseStartedMs >= reverseDurationMs) {
        stop_motion("STOP");
      }
      if (holding && (millis() - lastMotionMs > HOLD_FRESH_MS ||
                      millis() - lastTapeMs > MAX_RETRACE_MS)) {
        stop_motion("STOP");
      }
      if (client.available()) {                     // If there's bytes to read from the client, get input
        int ch = client.read();
        if (ch < 0) {
          continue;
        }
        if (ch != '\n') {
          if (length < sizeof(message) - 1) {
            message[length++] = char(ch);
          } else if (!overflow) {
            overflow = true;
            stop_motion("STOP");
          }
          continue;
        }

        message[length] = '\0';
        String raw_input = overflow ? String() : String(message);
        length = 0;
        overflow = false;
        raw_input.trim();

        // Stop commands from the laptop, passed to the Nano unchanged:
        //   STOP    - stop (quit, waiting, or still lost)
        //   LOST    - tape just lost: stop + line-lost beep
        //   ARRIVED - destination reached: stop + arrival beep
        if (raw_input == "STOP" || raw_input == "LOST" || raw_input == "ARRIVED") {
          stop_motion(raw_input);
          continue;
        }

        if (raw_input == "HOLD" && canHold && millis() - lastMotionMs <= HOLD_FRESH_MS
            && millis() - lastTapeMs < MAX_RETRACE_MS) {
          Serial.println(heldLeft + "," + heldRight + "," + heldDirection);
          lastMotionMs = millis();
          holding = true;
          continue;
        }

        if (raw_input == "RETRACE") {
          const unsigned long now = millis();
          const unsigned long duration = now - lastTapeMs;
          const bool canRetrace = holding && now - lastMotionMs <= HOLD_FRESH_MS
                                  && duration > 0 && duration <= MAX_RETRACE_MS;
          stop_motion("LOST");
          if (canRetrace) {
            reverseStartedMs = now;
            reverseDurationMs = duration;
            Serial.println(heldLeft + "," + heldRight + ",s");
          }
          continue;
        }

        // Anything that is not a number would make toFloat() return 0, which
        // means "drive straight". Treat it as STOP instead.
        if (!is_number(raw_input)) {
          stop_motion("STOP");
          continue;
        }

        if (reverseDurationMs) {
          stop_motion("STOP");
          continue;
        }

        float cte = raw_input.toFloat(); // convert raw_input into the actual cte float
        float dt = 0.2; // set to 0.2 for stability

        float left_factor = 1.0; // if robot leans right, increase left factor
        float right_factor = 1.0; // if robot leans left, increase right factor

        float speed_correction = pid_control(cte, dt); // perform PID control on received cte BEST VALUE: 0.25
        float left_side_speed = constrain(BASE_SPEED - speed_correction * left_factor, 0, TOP_SPEED);
        float right_side_speed = constrain(BASE_SPEED + speed_correction * right_factor, 0, TOP_SPEED);

        char direction = determine_direction(cte); // determine how to shift the car's movement based on CTE

        heldLeft = String(left_side_speed);
        heldRight = String(right_side_speed);
        heldDirection = String(direction);
        lastTapeMs = lastMotionMs = millis();
        canHold = true;
        holding = false;
        String pid_cmd = heldLeft + "," + heldRight + "," + heldDirection;
        Serial.println(pid_cmd); // send PID values to Arduino Nano
        client.println(pid_cmd); // send PID values back to laptop for debugging
      }
    }
    stop_motion("STOP");
    client.stop();                                  // Stop the client connecting.
    Serial.println("Client Disconnected.");
  }
}
