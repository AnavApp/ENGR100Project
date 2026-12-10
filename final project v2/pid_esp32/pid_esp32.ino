#include "esp_camera.h"
#include <WiFi.h>
#include "soc/soc.h"            // for turning off the brownout reset (added 2026-12-03)
#include "soc/rtc_cntl_reg.h"

// Select camera model
#define CAMERA_MODEL_AI_THINKER // Has PSRAM
#include "camera_pins.h"
#define port 5005

const char *ssid_STA = "ENGR100-400"; // Enter the router name
const char *password_STA = "notapwd777"; // Enter the router password

IPAddress local_IP(192, 168, 50, 227); // Set the IP address of ESP32 itself
IPAddress gateway(192, 168, 50, 1); // Gateway for this device is the AP/Object Detection ESP32's IP Address
IPAddress subnet(255, 255, 255, 0);

WiFiServer server(port);

void startCameraServer();

// define PID control constants
#define K_P 0.90   // 2026-12-03: was 0.75; turn harder at the end of the oval
#define K_I 0.00
#define K_D 0.25   // 2026-12-03: was 0.15; damp the overcorrection (flung left after the right turn)
#define BASE_SPEED 95   // 2026-12-03: was 100. Slower so the end of the oval turn is tracked; use 95 if it barely moves
#define TOP_SPEED 180   // 2026-12-03: was 255; wheels sprinted when the error spiked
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
    // 2026-12-03: two frame buffers, always send the newest frame. The camera
    // captures the next frame while the last one is still going out over Wi-Fi.
    config.fb_count = 2;
    config.grab_mode = CAMERA_GRAB_LATEST;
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
 
  // 2026-12-09: stronger colors so the tape colors separate (the camera saw them
  // washed out: green and orange came out almost the same). Changing these changes
  // how every tape looks: recalibrate the floor tape colors after uploading.
  // To go back to the camera's defaults, set COLOR_BOOST to 0.
#define COLOR_BOOST 1
#if COLOR_BOOST
  s->set_saturation(s, 2);   // color strength -2..2 (default 0)
  s->set_whitebal(s, 1);     // automatic white balance on
  s->set_awb_gain(s, 1);     // ...with automatic gain
#endif

  // 2026-12-09: slightly darker auto exposure. The picture was overexposed, so the
  // orange tape washed out toward white. Range -2..2 (default 0); try -2 if orange
  // still looks pale, 0 to undo. Recalibrate the floor tape colors after changing.
#define EXPOSURE_LEVEL -1
  s->set_exposure_ctrl(s, 1);            // automatic exposure stays on
  s->set_ae_level(s, EXPOSURE_LEVEL);
}

void WiFiSetup() {
  Serial.println("Connecting as station with static IP...");
  WiFi.disconnect();
  WiFi.mode(WIFI_STA);
  Serial.println(WiFi.config(local_IP, gateway, subnet) ? "Ready" : "Failed!");
  WiFi.begin(ssid_STA, password_STA);
  WiFi.setTxPower(WIFI_POWER_15dBm);  // added 2026-12-03: smaller current spikes (default 19.5 dBm)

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
}

float pid_control(float error, float dt) {
  static float integral = 0;
  static float lastError = 0;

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
  // added 2026-12-03: the board kept restarting with "Brownout detected" when
  // Wi-Fi started. Turn off the brownout reset so short voltage dips don't reboot it.
  WRITE_PERI_REG(RTC_CNTL_BROWN_OUT_REG, 0);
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

void loop() {
  // Put your main code here, to run repeatedly:
  WiFiClient client = server.available();           // Listen for incoming clients
  if (client) {                                     // If you get a client,
    while (client.connected()) {                    // Loop while the client's connected
      if (client.available()) {                     // If there's bytes to read from the client, get input
        String raw_input = client.readStringUntil('\n'); // read in until newline character
        raw_input.trim();

        // STOP if no line is detected
        if (raw_input == "STOP") {
          Serial.println(raw_input); // send STOP command to the Arduino Nano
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

        String pid_cmd = String(left_side_speed) + "," + String(right_side_speed) + "," + String(direction);
        Serial.println(pid_cmd); // send PID values to Arduino Nano
        client.println(pid_cmd); // send PID values back to laptop for debugging
      }
    }
    Serial.println("STOP");
    client.stop();                                  // Stop the client connecting.
    Serial.println("Client Disconnected.");
  }
}
