// marker_cam_esp32.ino - front ESP32-CAM: destination-marker video stream only.
//
// Design: docs/lld/controllers/esp32-bridge.md#front-camera-sketch
//
// Streams at http://<ip>/stream. It has no command server and is not wired to
// the Nano, so it cannot move the rover. Serial is only for USB debugging.
//
// Before compiling: copy secrets.h.example to secrets.h and fill it in.

#include "esp_camera.h"
#include <WiFi.h>

#define CAMERA_MODEL_AI_THINKER  // Has PSRAM
#include "camera_pins.h"
#include "secrets.h"

// ---- Network: must match front_cam_ip in project/config/rover.toml ----
IPAddress local_IP(192, 168, 50, 228);
IPAddress gateway(192, 168, 50, 1);
IPAddress subnet(255, 255, 255, 0);

const unsigned long COLOR_LOCK_DELAY_MS = 2000;
#define LOCK_WHITE_BALANCE 1
#define LOCK_EXPOSURE 0

bool colorsLocked = false;
unsigned long cameraStartMs = 0;

void startCameraServer();  // app_httpd.cpp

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
  config.frame_size = FRAMESIZE_QVGA;
  config.jpeg_quality = 12;
  config.fb_count = 1;
  config.grab_mode = CAMERA_GRAB_WHEN_EMPTY;
  config.fb_location = psramFound() ? CAMERA_FB_IN_PSRAM : CAMERA_FB_IN_DRAM;

  esp_err_t err = esp_camera_init(&config);
  if (err != ESP_OK) {
    Serial.printf("Camera init failed with error 0x%x\n", err);
    return false;
  }
  sensor_t *s = esp_camera_sensor_get();
  s->set_framesize(s, FRAMESIZE_QVGA);
  s->set_vflip(s, 0);
  s->set_hmirror(s, 0);
  cameraStartMs = millis();
  Serial.println("Camera initialized.");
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
  Serial.println("Camera colours locked.");
}

void wifiSetup() {
  WiFi.disconnect();
  WiFi.mode(WIFI_STA);
  WiFi.config(local_IP, gateway, subnet);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  Serial.print("Connecting to Wi-Fi");
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }
  Serial.println();
  Serial.print("Stream: http://");
  Serial.print(WiFi.localIP());
  Serial.println("/stream");
  WiFi.setAutoReconnect(true);
}

void setup() {
  Serial.begin(115200);
  cameraSetup();
  wifiSetup();
  startCameraServer();
}

void loop() {
  lockCameraColors();
  delay(100);
}
