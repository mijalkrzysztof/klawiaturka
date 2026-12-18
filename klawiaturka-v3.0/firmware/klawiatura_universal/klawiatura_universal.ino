#include <Arduino.h>
#include "Zigbee.h"
#include "esp_pm.h"
#include "esp_sleep.h"
#include "esp_err.h"
#include "driver/gpio.h"
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"
#include "freertos/queue.h"
#include <math.h>

// Zmien na 1 TYLKO po sprawdzeniu zasilania i polaryzacji LED.
#define HAS_RGB 0
#define LED_POWER_ACTIVE_HIGH 1
#if HAS_RGB
#include <Adafruit_NeoPixel.h>
#endif

#ifndef ZIGBEE_MODE_ED
#error "Wybierz Zigbee ED w Arduino IDE"
#endif

// Beetle ESP32-C6 / Arduino ESP32 4.0.0
// Zachowany protokol Zigbee2MQTT V5, bez LED.
constexpr uint8_t ROWS=3, COLS=4, KEYS=ROWS*COLS;
static_assert(ROWS>=1 && ROWS<=6 && COLS>=1 && COLS<=6 && KEYS<=24, "Nieobslugiwana matryca");
constexpr uint8_t RESET_PIN=9, BATTERY_PIN=0;
constexpr uint8_t rowPins[]={21,22,23};
constexpr uint8_t colPins[]={20,19,16,17};
static_assert(sizeof(rowPins)==ROWS && sizeof(colPins)==COLS,"Dopasuj piny do matrycy");
constexpr uint32_t DEBOUNCE_MS=25, DOUBLE_MS=300, HOLD_MS=800;
constexpr uint32_t RESET_MS=5000, IDLE_MS=5000;
constexpr uint32_t BATTERY_INTERVAL=12UL*60UL*60UL*1000UL;
constexpr uint32_t RETRY_MS=60000;
constexpr bool ENABLE_LOW_POWER=true;
constexpr bool DEBUG_LOG=true;
constexpr float BATTERY_FACTOR=2.0f, BATTERY_CALIBRATION=1.0f;
ZigbeeAnalog zbKeyboard(1);
struct KeyState {
  bool raw=false, stable=false, holdSent=false;
  uint8_t clicks=0;
  uint32_t changedAt=0, pressedAt=0, releasedAt=0;
};
KeyState keys[KEYS];
bool zigbeeStarted=false, lastConnected=false;
bool resetActive=false, resetDone=false;
uint32_t resetStart=0, lastActivity=0;
uint32_t lastBatteryAttempt=0, lastBatteryReport=0;
bool batteryReported=false, batteryAttempted=false;
uint16_t pendingBattery=0;
uint32_t lastPeriodicReport=0;
bool periodicReported=false, bootReportPending=true;
bool pmReady=false, lockHeld=false, idleMode=false;
esp_pm_lock_handle_t activeLock=nullptr;
SemaphoreHandle_t wakeSignal=nullptr;

void IRAM_ATTR keyInterrupt(void* pin) {
  gpio_intr_disable((gpio_num_t)(uintptr_t)pin);
  BaseType_t woken=pdFALSE;
  if (wakeSignal) xSemaphoreGiveFromISR(wakeSignal,&woken);
  if (woken) portYIELD_FROM_ISR();
}

void keepAwake() {
  if (pmReady && !lockHeld) {
    if (esp_pm_lock_acquire(activeLock)==ESP_OK) lockHeld=true;
  }
}

void rowsHighZ() {
  for (uint8_t r:rowPins) pinMode(r,INPUT);
}

void rowsLow() {
  for (uint8_t r:rowPins) {
    digitalWrite(r,LOW);
    pinMode(r,OUTPUT);
  }
}

bool anyColumnLow() {
  for (uint8_t c:colPins) if (digitalRead(c)==LOW) return true;
  return digitalRead(RESET_PIN)==LOW;
}

void disableWakePins() {
  esp_sleep_disable_wakeup_source(ESP_SLEEP_WAKEUP_GPIO);
  for (uint8_t c:colPins) gpio_wakeup_disable((gpio_num_t)c);
  gpio_wakeup_disable((gpio_num_t)RESET_PIN);
}

bool armWakePins() {
  for (uint8_t c:colPins) {
    if (gpio_wakeup_enable((gpio_num_t)c,GPIO_INTR_LOW_LEVEL)!=ESP_OK) return false;
  }
  if (gpio_wakeup_enable((gpio_num_t)RESET_PIN,GPIO_INTR_LOW_LEVEL)!=ESP_OK) return false;
  return esp_sleep_enable_gpio_wakeup()==ESP_OK;
}

void beginPowerManagement() {
  if (!ENABLE_LOW_POWER) return;
  wakeSignal=xSemaphoreCreateBinary();
  if (!wakeSignal) return;
  if (esp_pm_lock_create(ESP_PM_NO_LIGHT_SLEEP,0,"keyboard",&activeLock)!=ESP_OK) {
    Serial.println("PM lock unavailable - normal mode"); return;
  }
  esp_pm_config_t cfg={};
  cfg.max_freq_mhz=160;
  cfg.min_freq_mhz=80;
  cfg.light_sleep_enable=true;
  esp_err_t err=esp_pm_configure(&cfg);
  if (err!=ESP_OK) {
    Serial.printf("PM unavailable: %s - normal mode\n",esp_err_to_name(err));
    esp_pm_lock_delete(activeLock); activeLock=nullptr; return;
  }
  pmReady=true;
  keepAwake();
  // Sprawdz obsluge GPIO wakeup, zanim wlaczysz sleepy radio.
  bool ok=armWakePins();
  disableWakePins();
  if (!ok) {
    cfg.light_sleep_enable=false;
    esp_pm_configure(&cfg);
    if (lockHeld) esp_pm_lock_release(activeLock);
    lockHeld=false; pmReady=false;
    esp_pm_lock_delete(activeLock); activeLock=nullptr;
    Serial.println("GPIO wake unavailable - normal mode"); return;
  }
  Serial.println("PM auto Light Sleep: enabled");
}

float readBatteryVoltage() {
  uint32_t sum=0;
  for (int i=0;i<32;i++) { sum+=analogReadMilliVolts(BATTERY_PIN); delayMicroseconds(500); }
  return (sum/32.0f)/1000.0f*BATTERY_FACTOR*BATTERY_CALIBRATION;
}
uint8_t batteryPercent(float v) {
  return (uint8_t)roundf(constrain((v-3.3f)/0.9f*100.0f,0.0f,100.0f));
}
bool sendAnalog(uint16_t value) {
  if (!zigbeeStarted || !Zigbee.connected()) return false;
  return zbKeyboard.setAnalogInput((float)value) && zbKeyboard.reportAnalogInput();
}
void sendAction(uint8_t key,uint8_t action) {
  if (pendingBattery<1000) pendingBattery++;
  const char* names[]={"","single","double","hold"};
  uint16_t code=(key+1)*10+action;
  bool ok=sendAnalog(code);
  if (DEBUG_LOG) Serial.printf("Action: %u_%s | Code: %u\nZigbee report: %s\n",key+1,names[action],code,ok?"OK":"ERROR");
  lastActivity=millis();
}
void updateKey(uint8_t id,bool pressed) {
  KeyState &k=keys[id]; uint32_t now=millis();
  if (pressed || k.raw!=pressed) lastActivity=now;
  if (pressed!=k.raw) { k.raw=pressed; k.changedAt=now; }
  if (now-k.changedAt>=DEBOUNCE_MS && k.stable!=k.raw) {
    k.stable=k.raw;
    if (k.stable) {
      if (k.clicks && now-k.releasedAt>DOUBLE_MS) { sendAction(id,1); k.clicks=0; }
      k.pressedAt=now; k.holdSent=false;
    } else if (!k.holdSent) {
      k.clicks++; k.releasedAt=now;
      if (k.clicks>=2) { sendAction(id,2); k.clicks=0; }
    } else k.clicks=0;
  }
  if (k.stable && !k.holdSent && now-k.pressedAt>=HOLD_MS) {
    k.holdSent=true; k.clicks=0; sendAction(id,3);
  }
  if (!k.stable && !k.raw && k.clicks==1 && now-k.releasedAt>=DOUBLE_MS) {
    sendAction(id,1); k.clicks=0;
  }
}
void scanMatrix() {
  for (uint8_t r=0;r<ROWS;r++) {
    rowsHighZ(); digitalWrite(rowPins[r],LOW); pinMode(rowPins[r],OUTPUT);
    delayMicroseconds(20);
    for (uint8_t c=0;c<COLS;c++) updateKey(r*COLS+c,digitalRead(colPins[c])==LOW);
  }
  rowsHighZ();
}
bool keysBusy() {
  for (auto &k:keys) if (k.raw || k.stable || k.clicks) return true;
  return resetActive || digitalRead(RESET_PIN)==LOW;
}
void checkReset() {
  if (!zigbeeStarted) return;
  if (digitalRead(RESET_PIN)==LOW) {
    lastActivity=millis();
    if (!resetActive) { resetActive=true; resetStart=millis(); }
    if (!resetDone && millis()-resetStart>=RESET_MS) {
      resetDone=true; Zigbee.factoryReset();
    }
  } else { resetActive=false; resetDone=false; }
}
void checkConnection() {
  if (!zigbeeStarted) return;
  bool connected=Zigbee.connected();
  if (connected!=lastConnected) {
    lastConnected=connected; lastActivity=millis();
    if (connected) { batteryReported=false; periodicReported=false; bootReportPending=true; batteryAttempted=false; }
    if (DEBUG_LOG) Serial.println(connected?"ZIGBEE CONNECTED":"ZIGBEE DISCONNECTED");
  }
}
void checkBattery() {
  if (!zigbeeStarted || !lastConnected) return;
  uint32_t now=millis();
  bool due=!periodicReported || now-lastPeriodicReport>=BATTERY_INTERVAL;
  if (!due && !pendingBattery) return;
  if (batteryAttempted && now-lastBatteryAttempt<RETRY_MS) return;
  if (bootReportPending) {
    if (!sendAnalog(6000)) { batteryAttempted=true; lastBatteryAttempt=now; return; }
    bootReportPending=false;
  }
  float v=readBatteryVoltage();
  lastBatteryAttempt=now;
  if (v<2.5f || v>4.5f) { batteryAttempted=true; return; }
  bool ok=sendAnalog((uint16_t)roundf(v*1000.0f));
  batteryAttempted=!ok;
  if (ok) {
    batteryReported=true; lastBatteryReport=now;
    if (due) { periodicReported=true; lastPeriodicReport=now; }
    if (pendingBattery) pendingBattery--;
  }
  if (DEBUG_LOG) Serial.printf("BATTERY: %.3f V | %u%% / report: %s\n",v,batteryPercent(v),ok?"OK":"ERROR");
  if (batteryPercent(v)<=20 && DEBUG_LOG) Serial.println("WARNING: LOW BATTERY");
}

// Pozostaw wszystkie rzedy LOW podczas oczekiwania. Przerwanie budzi
// zadanie, a GPIO wakeup budzi CPU; stos Zigbee zachowuje wlasne timery.
// Nigdy nie wymuszamy esp_light_sleep_start() podczas pracy Zigbee.
void enterIdle() {
  if (!pmReady || idleMode || !lastConnected || keysBusy()) return;
  idleMode=true;
  xSemaphoreTake(wakeSignal,0);
  rowsLow();
  for (uint8_t c:colPins) attachInterruptArg(c,keyInterrupt,(void*)(uintptr_t)c,ONLOW);
  attachInterruptArg(RESET_PIN,keyInterrupt,(void*)(uintptr_t)RESET_PIN,ONLOW);
  if (!armWakePins()) {
    disableWakePins();
    for (uint8_t c:colPins) detachInterrupt(c);
    detachInterrupt(RESET_PIN); rowsHighZ(); idleMode=false;
    lastActivity=millis(); return;
  }
  if (anyColumnLow()) {
    disableWakePins();
    for (uint8_t c:colPins) detachInterrupt(c);
    detachInterrupt(RESET_PIN); rowsHighZ(); idleMode=false; lastActivity=millis(); return;
  }
  if (DEBUG_LOG) Serial.println("IDLE: automatic sleep allowed");
  if (lockHeld && esp_pm_lock_release(activeLock)==ESP_OK) lockHeld=false;
}
void leaveIdle() {
  keepAwake();
  disableWakePins();
  for (uint8_t c:colPins) detachInterrupt(c);
  detachInterrupt(RESET_PIN);
  rowsHighZ(); idleMode=false;
  lastActivity=millis();
}

#if HAS_RGB
constexpr uint8_t LED_DATA=6, LED_EN=7;
Adafruit_NeoPixel pixels(KEYS, LED_DATA, NEO_GRB+NEO_KHZ800);
QueueHandle_t rgbQueue=nullptr;
uint32_t rgbColors[KEYS];
bool rgbEnabled=false, rgbPowered=false;
uint8_t brightness=15, effect=0, timeoutSec=5;
uint32_t rgbActivity=0, rgbFrame=0;
bool rgbTouched=false;
void onRgb(float value) {
  if (!isfinite(value) || value<0 || value>16777215 || floorf(value)!=value) return;
  uint32_t cmd=(uint32_t)value;
  if (rgbQueue) xQueueSend(rgbQueue,&cmd,0);
}
void powerRgb(bool on) {
  if (on==rgbPowered) return;
  if (!on) { pixels.clear(); pixels.show(); pinMode(LED_DATA,OUTPUT); digitalWrite(LED_DATA,LOW); }
  digitalWrite(LED_EN,on?LED_POWER_ACTIVE_HIGH:!LED_POWER_ACTIVE_HIGH);
  rgbPowered=on;
  if (on) { delay(1); pixels.clear(); pixels.show(); }
}
void rgbSetup() {
  pinMode(LED_EN,OUTPUT); digitalWrite(LED_EN,!LED_POWER_ACTIVE_HIGH);
  pixels.begin(); digitalWrite(LED_DATA,LOW);
  for(auto &c:rgbColors) c=0x168aff;
  rgbQueue=xQueueCreate(32,sizeof(uint32_t));
  zbKeyboard.addAnalogOutput();
  zbKeyboard.setAnalogOutputDescription("RGB command");
  zbKeyboard.setAnalogOutputResolution(1);
  zbKeyboard.setAnalogOutputMinMax(0,16777215);
  zbKeyboard.onAnalogOutputChange(onRgb);
}
void rgbLoop() {
  uint32_t cmd;
  while(rgbQueue && xQueueReceive(rgbQueue,&cmd,0)==pdTRUE) {
    if(cmd<=1) { rgbEnabled=cmd; rgbTouched=true; rgbActivity=millis(); }
    else if(cmd>=1000 && cmd<=1100) brightness=cmd-1000;
    else if(cmd>=2000 && cmd<=2005) effect=cmd-2000;
    else if(cmd>=3000 && cmd<=3060) timeoutSec=cmd-3000;
    else if(cmd>=8388608UL) {
      uint32_t v=cmd-8388608UL; uint8_t k=v>>18;
      if(k<KEYS) rgbColors[k]=pixels.Color(((v>>12)&63)*255/63,((v>>6)&63)*255/63,(v&63)*255/63);
    }
    lastActivity=millis();
  }
  for(auto &k:keys) if(k.raw || k.stable) {rgbActivity=millis(); rgbTouched=true;}
  bool on=rgbEnabled && brightness && (timeoutSec==0 || (rgbTouched && millis()-rgbActivity<1000UL*timeoutSec));
  powerRgb(on);
  if(!on || millis()-rgbFrame<40) return;
  rgbFrame=millis();
  // Profil limitowany do 25% przy zasilaniu z ogniwa; zmien dopiero po ocenie zasilania.
  uint8_t level=min((int)brightness,25)*255/100;
  if(effect==3) level=(uint8_t)(level*(0.2f+0.8f*(0.5f+0.5f*sinf(millis()/450.0f))));
  pixels.setBrightness(level);
  for(uint8_t k=0;k<KEYS;k++) {
    uint32_t color=rgbColors[k];
    if(effect==1 && keys[k].stable) color=0xffffff;
    if(effect==4 || effect==5) color=pixels.ColorHSV((uint16_t)(millis()*20UL+k*(effect==5?5000:2700)));
    pixels.setPixelColor(k,color);
  }
  pixels.show();
}
#endif

void setup() {
  Serial.begin(115200);
  analogReadResolution(12);
  analogSetPinAttenuation(BATTERY_PIN,ADC_11db);
  pinMode(RESET_PIN,INPUT_PULLUP);
  rowsHighZ();
  for (uint8_t c:colPins) pinMode(c,INPUT_PULLUP);
  Serial.println("BEETLE ESP32-C6 KEYBOARD v2.0 UNIVERSAL");
  if (!Zigbee.role(ZIGBEE_END_DEVICE)) { Serial.println("ERROR: Zigbee role"); return; }
  beginPowerManagement();
  if (pmReady) Zigbee.setRxOnWhenIdle(false);
  char model[24];
  snprintf(model,sizeof(model),"KB2-%ux%u-%c",ROWS,COLS,HAS_RGB?'R':'N');
  zbKeyboard.setManufacturerAndModel("CustomDIY",model);
  zbKeyboard.addAnalogInput();
  zbKeyboard.setAnalogInputDescription("Keyboard action and battery");
  zbKeyboard.setAnalogInputResolution(1);
  zbKeyboard.setAnalogInputMinMax(0,6000);
#if HAS_RGB
  rgbSetup();
#endif
  Zigbee.addEndpoint(&zbKeyboard);
  Zigbee.setTimeout(30000);
  if (!Zigbee.begin()) { Serial.println("ERROR: Zigbee begin"); return; }
  zigbeeStarted=true; lastActivity=millis();
  Serial.println("ZIGBEE START OK / Keyboard 3x4 ready");
}

void loop() {
  if (idleMode) {
    bool hit=anyColumnLow();
    if (!hit) hit=xSemaphoreTake(wakeSignal,pdMS_TO_TICKS(50))==pdTRUE;
    hit=hit || anyColumnLow();
    uint32_t now=millis();
    bool due=(!periodicReported || now-lastPeriodicReport>=BATTERY_INTERVAL || pendingBattery)
             && (!batteryAttempted || now-lastBatteryAttempt>=RETRY_MS);
#if HAS_RGB
    bool rgbPending=rgbQueue && uxQueueMessagesWaiting(rgbQueue)>0;
#else
    bool rgbPending=false;
#endif
    if (hit || due || rgbPending || !Zigbee.connected()) {leaveIdle(); scanMatrix();}
    else return;
  } else scanMatrix();
  checkReset(); checkConnection();
  checkBattery();
#if HAS_RGB
  rgbLoop();
  bool canSleep=!rgbPowered;
#else
  bool canSleep=true;
#endif
  if (pmReady && lastConnected && canSleep && !keysBusy() && millis()-lastActivity>=IDLE_MS) enterIdle();
  delay(2);
}
