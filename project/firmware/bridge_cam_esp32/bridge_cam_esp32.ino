// bridge_cam_esp32.ino - downward ESP32-CAM: tape video stream + command bridge.
//
// Design: docs/lld/controllers/esp32-bridge.md
//
// 1. Streams the downward camera at http://<ip>/stream (app_httpd.cpp, unchanged).
// 2. TCP server on COMMAND_PORT: passes bytes both ways between the laptop and
//    the Nano's serial line, without changing them. One client at a time.
// 3. Sends STOP to the Nano when the laptop disconnects or Wi-Fi drops.
//
// No steering or PID logic lives here any more; that runs on the laptop.
//
// Serial (U0TXD/U0RXD) is the Nano's command line. Do not add debug prints
// after setup(): the Nano would reject them and stop.
//
// Before compiling: copy secrets.h.example to secrets.h and fill it in.
// While flashing: unplug the Nano TX -> ESP32 RX wire.

#include "esp_camera.h"
#include <WiFi.h>

#define CAMERA_MODEL_AI_THINKER  // Has PSRAM
#include "camera_pins.h"
#include "secrets.h"

// ---- Network: must match [network] in project/config/rover.toml ----
IPAddress local_IP(192, 168, 50, 227);
IPAddress gateway(192, 168, 50, 1);
IPAddress subnet(255, 255, 255, 0);
const uint16_t COMMAND_PORT = 5005;

// ---- Camera colour locking ----
// Auto white balance makes tape colours drift as the view changes. After a
// warm-up, freeze it. Exposure locking is off by default because on some
// boards it freezes at a poor value; turn it on if colours still drift and
// check the picture brightness in the browser.
const unsigned long COLOR_LOCK_DELAY_MS = 2000;
#define LOCK_WHITE_BALANCE 1
#define LOCK_EXPOSURE 0

WiFiServer server(COMMAND_PORT);
WiFiClient client;
bool hadClient = false;
bool wifiWasUp = false;
bool colorsLocked = false;
unsigned long cameraStartMs = 0;

void startCameraServer();  // app_httpd.cpp

void sendStopToNano() {
  // The leading newline ends any half-received line; the Nano rejects that
  // fragment (and stops), then gets a clean STOP.
  Serial.print("\nSTOP\n");
}

bool cameraSetup() {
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
  config.frame_size = FRAMESIZE_QVGA;  // 320x240: fast, enough for tape
  config.jpeg_quality = 12;
  config.fb_count = 1;
  config.grab_mode = CAMERA_GRAB_WHEN_EMPTY;
  config.fb_location = psramFound() ? CAMERA_FB_IN_PSRAM : CAMERA_FB_IN_DRAM;

  if (esp_camera_init(&config) != ESP_OK) {
    return false;
  }
  sensor_t *s = esp_camera_sensor_get();
  s->set_framesize(s, FRAMESIZE_QVGA);
  s->set_vflip(s, 0);
  s->set_hmirror(s, 0);
  cameraStartMs = millis();
  return true;
}

void lockCameraColors() {
  if (colorsLocked || millis() - cameraStartMs < COLOR_LOCK_DELAY_MS) {
    return;
  }
  sensor_t *s = esp_camera_sensor_get();
  if (s != nullptr) {
#if LOCK_WHITE_BALANCE
    s->set_whitebal(s, 0);
    s->set_awb_gain(s, 0);
#endif
#if LOCK_EXPOSURE
    s->set_exposure_ctrl(s, 0);
    s->set_gain_ctrl(s, 0);
#endif
  }
  colorsLocked = true;
}

void wifiSetup() {
  WiFi.disconnect();
  WiFi.mode(WIFI_STA);
  WiFi.setSleep(false);  // lower, steadier latency for commands
  WiFi.config(local_IP, gateway, subnet);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  while (WiFi.status() != WL_CONNECTED) {
    delay(250);
  }
  WiFi.setAutoReconnect(true);
  wifiWasUp = true;
}

void checkWifi() {
  bool up = WiFi.status() == WL_CONNECTED;
  if (wifiWasUp && !up) {
    sendStopToNano();
    if (client) {
      client.stop();
    }
    hadClient = false;
  }
  wifiWasUp = up;
}

void acceptClient() {
  WiFiClient incoming = server.available();
  if (incoming) {
    if (hadClient && client.connected()) {
      incoming.stop();  // one client at a time: refuse the newcomer
    } else {
      client = incoming;
      client.setNoDelay(true);
      hadClient = true;
    }
  }
  if (hadClient && !client.connected()) {
    sendStopToNano();
    client.stop();
    hadClient = false;
  }
}

void pumpTcpToSerial() {
  uint8_t buf[64];
  int budget = 512;  // bounded so the loop keeps servicing everything else
  while (client.available() > 0 && budget > 0) {
    int n = client.read(buf, sizeof(buf));
    if (n <= 0) {
      break;
    }
    Serial.write(buf, n);
    budget -= n;
  }
}

void pumpSerialToTcp() {
  uint8_t buf[64];
  int n = Serial.available();
  if (n <= 0) {
    return;
  }
  if (n > (int)sizeof(buf)) {
    n = sizeof(buf);
  }
  n = Serial.readBytes(buf, n);
  if (hadClient && client.connected()) {
    client.write(buf, n);
  }
  // With no client, Nano events are read and dropped so stale data is not
  // delivered to the next client.
}

void setup() {
  Serial.begin(115200);
  sendStopToNano();
  cameraSetup();  // on failure the stream is unavailable; the laptop sees a camera error
  wifiSetup();
  startCameraServer();
  server.begin();
}

void loop() {
  lockCameraColors();
  checkWifi();
  acceptClient();
  if (hadClient && client.connected()) {
    pumpTcpToSerial();
  }
  pumpSerialToTcp();
  delay(1);  // let the Wi-Fi and HTTP tasks run
}
