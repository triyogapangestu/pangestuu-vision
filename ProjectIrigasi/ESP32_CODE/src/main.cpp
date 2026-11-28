#include <Arduino.h>
#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>
#include <DHT.h>
#include <Wire.h>
#include <BH1750.h>
#include <LiquidCrystal_I2C.h>
#include <esp_task_wdt.h>   // ← untuk kelola watchdog timer ESP32

// ========== KONFIGURASI ==========
const char* ssid = "Pangestuu";
const char* password = "082288331694";
const char* serverUrl = "https://triyogapangestu31.pythonanywhere.com/api/esp32/data";

// ========== PIN SENSOR (TIDAK BERUBAH) ==========
#define SOIL_PIN        34
#define SOIL_PH_PIN     33 
#define TDS_PIN         35
#define TRIG_PIN        26
#define ECHO_PIN        15

// ========== PIN POMPA IRIGASI (TIDAK BERUBAH) ==========
#define PUMP_TOREN      14
#define PUMP_IRIGASI    12
#define PUMP_DOSING     13

// ========== KONSTANTA (TIDAK BERUBAH) ==========
const float TINGGI_TOREN = 60.0;

// ========== SETPOINT IRIGASI (TIDAK BERUBAH) ==========
float target_soil_min = 40.0;
float target_soil_max = 70.0;

// ========== VARIABEL IRIGASI (TIDAK BERUBAH) ==========
float soilMoisture = 0;
float soilMoisturePH = 0; 
float phValue = 7.0;
float tdsValue     = 0;
float waterLevel   = 0;

bool pumpToren   = false;
bool pumpIrigasi = false;
bool pumpDosing  = false;

String modeToren   = "auto";
String modeIrigasi = "auto";
String modeDosing  = "auto";

unsigned long lastSend   = 0;
unsigned long lastSensor = 0;

// ============================================================
//   TAMBAHAN GREENHOUSE — PIN
// ============================================================
#define DHT_PIN          4
#define DHT_TYPE         DHT22

#define PUMP_PESTISIDA   25
#define PUMP_PENGEMBUNAN 27
#define RELAY_GROW_LIGHT 32
#define RELAY_KIPAS      19

// ============================================================
//   TAMBAHAN GREENHOUSE — OBJEK SENSOR
// ============================================================
DHT    dht(DHT_PIN, DHT_TYPE);
BH1750 lightMeter;
bool   bh1750_ok = false;

// ============================================================
//   TAMBAHAN LCD 16x2 I2C
// ============================================================
LiquidCrystal_I2C lcd(0x27, 16, 2);
bool lcd_ok = false;
uint8_t lcd_addr = 0x27;

unsigned long lastLcdSwitch = 0;
int lcdPage = 0;

// ============================================================
//   TAMBAHAN GREENHOUSE — VARIABEL SENSOR
// ============================================================
float temperature  = 28.0;
float humidity     = 65.0;
float luxValue     = 10000.0;

// ============================================================
//   TAMBAHAN GREENHOUSE — VARIABEL AKTUATOR
// ============================================================
bool pumpPestisida    = false;
bool pumpPengembunan  = false;
bool relayGrowLight   = false;
bool relayKipas       = false;

// ============================================================
//   TAMBAHAN GREENHOUSE — MODE
// ============================================================
String modePestisida   = "auto";
String modePengembunan = "auto";
String modeGrowlight   = "auto";
String modeKipas       = "auto";

// ============================================================
//   TAMBAHAN GREENHOUSE — SETPOINT
// ============================================================
float setpointTempFan   = 32.0;
float setpointTempMist  = 35.0;
float setpointTargetLux = 10000.0;

// ============================================================
//   SETUP
// ============================================================
void setup() {
  Serial.begin(115200);
  delay(1000);

  Serial.println("\n============================================");
  Serial.println("   SMART DRIP IRRIGATION + GREENHOUSE");
  Serial.println("============================================\n");

  pinMode(PUMP_TOREN,   OUTPUT);
  pinMode(PUMP_IRIGASI, OUTPUT);
  pinMode(PUMP_DOSING,  OUTPUT);
  digitalWrite(PUMP_TOREN,   HIGH);
  digitalWrite(PUMP_IRIGASI, HIGH);
  digitalWrite(PUMP_DOSING,  HIGH);

  pinMode(PUMP_PESTISIDA,   OUTPUT);
  pinMode(PUMP_PENGEMBUNAN, OUTPUT);
  pinMode(RELAY_GROW_LIGHT, OUTPUT);
  pinMode(RELAY_KIPAS,      OUTPUT);
  digitalWrite(PUMP_PESTISIDA,   HIGH);
  digitalWrite(PUMP_PENGEMBUNAN, HIGH);
  digitalWrite(RELAY_GROW_LIGHT, HIGH);
  digitalWrite(RELAY_KIPAS,      HIGH);

  dht.begin();
  Serial.println("✅ DHT22 init");

  // ── PIN ULTRASONIK (sekali saja di setup) ──
  pinMode(TRIG_PIN, OUTPUT);
  pinMode(ECHO_PIN, INPUT);
  digitalWrite(TRIG_PIN, LOW);

  Wire.begin(21, 22);
  delay(150);

  Serial.println("🔍 Scan I2C...");
  bool found = false;
  bool found_0x27 = false;
  bool found_0x3F = false;
  for (byte a = 1; a < 127; a++) {
    Wire.beginTransmission(a);
    if (Wire.endTransmission() == 0) {
      Serial.printf("   Device I2C ditemukan di 0x%02X\n", a);
      found = true;
      if (a == 0x27) found_0x27 = true;
      if (a == 0x3F) found_0x3F = true;
    }
  }
  if (!found) Serial.println("   ⚠️  Tidak ada device I2C — cek SDA=21, SCL=22, VCC=3.3V");

  if (lightMeter.begin(BH1750::CONTINUOUS_HIGH_RES_MODE, 0x23, &Wire)) {
    bh1750_ok = true;
    Serial.println("✅ BH1750 OK (0x23)");
  }
  else if (lightMeter.begin(BH1750::CONTINUOUS_HIGH_RES_MODE, 0x5C, &Wire)) {
    bh1750_ok = true;
    Serial.println("✅ BH1750 OK (0x5C)");
  }
  else {
    bh1750_ok = false;
    Serial.println("⚠️  BH1750 GAGAL — cek wiring. Lux = 10000 (default)");
  }

  if (found_0x27) {
    lcd_addr = 0x27;
    lcd_ok = true;
    Serial.println("✅ LCD terdeteksi (0x27)");
  } else if (found_0x3F) {
    lcd_addr = 0x3F;
    lcd_ok = true;
    Serial.println("✅ LCD terdeteksi (0x3F)");
  } else {
    lcd_ok = false;
    Serial.println("⚠️  LCD tidak terdeteksi (cek alamat 0x27/0x3F)");
  }

  if (lcd_ok) {
    lcd = LiquidCrystal_I2C(lcd_addr, 16, 2);
    lcd.init();
    lcd.backlight();
    lcd.clear();
    lcd.setCursor(0, 0);
    lcd.print("Smart Greenhouse");
    lcd.setCursor(0, 1);
    lcd.print("Booting...");
  }

  WiFi.begin(ssid, password);
  Serial.print("Menghubungkan ke WiFi");
  int attempts = 0;
  while (WiFi.status() != WL_CONNECTED && attempts < 30) {
    delay(500);
    Serial.print(".");
    attempts++;
  }
  if (WiFi.status() == WL_CONNECTED) {
    Serial.println("\n✅ WiFi connected!");
    Serial.print("📡 IP: ");
    Serial.println(WiFi.localIP());
    Serial.println("🌐 Server: triyogapangestu31.pythonanywhere.com");
    if (lcd_ok) {
      lcd.clear();
      lcd.setCursor(0, 0);
      lcd.print("WiFi OK! Cloud  ");
      lcd.setCursor(0, 1);
      lcd.print("Connecting...   ");
    }
  } else {
    Serial.println("\n❌ Gagal koneksi WiFi!");
    if (lcd_ok) {
      lcd.clear();
      lcd.setCursor(0, 0);
      lcd.print("WiFi GAGAL      ");
      lcd.setCursor(0, 1);
      lcd.print("Cek SSID/PASS   ");
    }
  }

  Serial.println("\n✅ Sistem siap!\n");

  // ── Watchdog Timer: set timeout 30 detik ──
  // Default WDT ESP32 = 5 detik, terlalu pendek untuk HTTP ke cloud (bisa 1-15 detik)
  // 30 detik cukup untuk worst-case PythonAnywhere response time
  esp_task_wdt_init(30, true);
  esp_task_wdt_add(NULL);
}

// ============================================================
//   FUNGSI IRIGASI — TIDAK BERUBAH SAMA SEKALI
// ============================================================
float bacaSoilPersen() {
  int raw = analogRead(SOIL_PIN);
  int ADC_BASAH   = 800;
  int ADC_KERING  = 2300;
  float persen = map(raw, ADC_KERING, ADC_BASAH, 0, 100);
  persen = constrain(persen, 0, 100);
  return persen;
}
float bacaSoilPH() {
  int raw = analogRead(SOIL_PH_PIN);
  int ADC_BASAH   = 800;
  int ADC_KERING  = 2300;
  float persen = map(raw, ADC_KERING, ADC_BASAH, 0, 100);
  persen = constrain(persen, 0, 100);
  return persen;
}
float moistureToPH(float moisture) {
    // Konversi soil moisture (0-100%) ke pH (5.5 - 7.0)
    float ph = 5.5 + (moisture / 100) * 1.5;
    if (ph < 4.5) ph = 4.5;
    if (ph > 8.0) ph = 8.0;
    return ph;
}

float bacaTDS() {
  long total = 0;
  for (int i = 0; i < 5; i++) {
    total += analogRead(TDS_PIN);
    delayMicroseconds(100);
  }
  int raw = total / 5;
  // Kalibrasi dari data aktual: raw ~595, alat ukur ~105 ppm
  // faktor = 105 / 595 = 0.1765 (konfirmasi dari 3 pembacaan)
  float tds = raw * 0.1765;
  if (tds > 3000) tds = 3000;
  if (tds < 0)    tds = 0;
  return tds;
}

// ============================================================
//   SENSOR ULTRASONIK — 1 SAMPEL + SMOOTHING
//
//   ROOT CAUSE WATCHDOG: pulseIn() bersifat blocking penuh —
//   tidak bisa diinterrupt watchdog sama sekali. Meski pakai
//   yield() atau 3 sampel, kalau total waktu pulseIn melebihi
//   ~500ms watchdog tetap crash.
//
//   FIX: 1 sampel, timeout 5000µs (max jarak ~85cm, cukup
//   untuk toren 60cm). Total blocking < 5ms per cycle.
//   Noise diatasi smoothing agresif (85% lama + 15% baru).
// ============================================================
float bacaUltrasonik() {
  digitalWrite(TRIG_PIN, LOW);
  delayMicroseconds(2);
  digitalWrite(TRIG_PIN, HIGH);
  delayMicroseconds(10);
  digitalWrite(TRIG_PIN, LOW);

  // Timeout 5000µs = max ~85cm, jauh di bawah watchdog threshold
  long duration = pulseIn(ECHO_PIN, HIGH, 5000);

  if (duration == 0) return waterLevel; // tidak ada echo

  float jarak = duration * 0.034 / 2;
  float level = ((TINGGI_TOREN - jarak) / TINGGI_TOREN) * 100;
  level = constrain(level, 0, 100);

  // Smoothing agresif: noise teredam, perubahan air tetap terbaca
  static bool firstRead = true;
  if (firstRead) { firstRead = false; return level; }
  return (waterLevel * 0.85f) + (level * 0.15f);
}

void bacaSensor() {
  soilMoisture = bacaSoilPersen();
  soilMoisturePH = bacaSoilPH();  
  phValue = moistureToPH(soilMoisturePH);
  tdsValue     = bacaTDS();
  waterLevel   = bacaUltrasonik();

  Serial.printf("🌱 Soil: %.1f%%", soilMoisture);
  if      (soilMoisture < target_soil_min) Serial.print(" (KERING)");
  else if (soilMoisture > target_soil_max) Serial.print(" (BASAH)");
  else                                     Serial.print(" (LEMBAB)");
  Serial.printf(" | 🌱 Soil2(pH): %.1f%%", soilMoisturePH); 
  Serial.printf(" | 💊 TDS: %.1fppm | 🛢️ Air: %.1f%%\n", tdsValue, waterLevel);
  Serial.printf("   📊 Setpoint: MIN=%.0f%% | MAX=%.0f%%\n", target_soil_min, target_soil_max);

  float t = dht.readTemperature();
  float h = dht.readHumidity();
  if (!isnan(t)) temperature = t;
  if (!isnan(h)) humidity    = h;

  if (bh1750_ok) {
    float lux = lightMeter.readLightLevel();
    if (lux >= 0) {
      luxValue = lux;
    }
  } else {
    luxValue = -1;
  }

  if (luxValue >= 0) {
    Serial.printf("🌡️  %.1f°C | 💧 %.1f%% | ☀️  %.0flux\n",
                  temperature, humidity, luxValue);
  } else {
    Serial.printf("🌡️  %.1f°C | 💧 %.1f%% | ☀️  SENSOR GAGAL\n",
                  temperature, humidity);
  }
  Serial.printf("   Kipas:%s Mist:%s GL:%s Pest:%s\n",
                relayKipas      ? "ON" : "off",
                pumpPengembunan ? "ON" : "off",
                relayGrowLight  ? "ON" : "off",
                pumpPestisida   ? "ON" : "off");
}

// ============================================================
//   FIX: LCD WATCHDOG — auto re-init berkala
//
//   MASALAH: LCD kadang tampil karakter acak/aneh setelah
//   beberapa saat normal — disebabkan noise I2C atau tegangan
//   drop sesaat saat relay switching, yang membuat internal
//   state LCD (HD44780) korup.
//
//   FIX: re-init LCD secara berkala (tiap 60 detik) untuk
//   "menyegarkan" ulang konfigurasi internal LCD tanpa
//   mengganggu tampilan secara signifikan (re-init cepat, <50ms)
// ============================================================
unsigned long lastLcdReinit = 0;

void updateLCD() {
  if (!lcd_ok) return;

  unsigned long now = millis();

  // Re-init LCD tiap 30 detik untuk cegah karakter acak
  // lcd.clear() saja (bukan lcd.init()) — init terlalu lama/blocking
  if (now - lastLcdReinit >= 30000) {
    lastLcdReinit = now;
    lcd.clear();
    Serial.println("🔄 LCD: clear berkala");
  }

  lcd.setCursor(0, 0);
  if (WiFi.status() == WL_CONNECTED) {
    lcd.print("WiFi:OK  ESP:RUN");
  } else {
    lcd.print("WiFi: TERPUTUS  ");
  }

  if (now - lastLcdSwitch >= 3000) {
    lastLcdSwitch = now;
    lcdPage = (lcdPage + 1) % 6;
    lcd.setCursor(0, 1);
    lcd.print("                ");
  }

  lcd.setCursor(0, 1);
  char buf[17];
  switch (lcdPage) {
    case 0:
      snprintf(buf, sizeof(buf), "Soil:%5.1f%%      ", soilMoisture);
      break;
    case 1:
      snprintf(buf, sizeof(buf), "TDS :%5.0f ppm  ", tdsValue);
      break;
    case 2:
    snprintf(buf, sizeof(buf), "pH   :%5.2f      ", phValue);
      break;
    case 3:
      snprintf(buf, sizeof(buf), "Suhu:%5.1f C    ", temperature);
      break;
    case 4:
      snprintf(buf, sizeof(buf), "Humi:%5.1f%%      ", humidity);
      break;
    case 5:
      if (luxValue >= 0) {
        snprintf(buf, sizeof(buf), "Lux :%6.0f lux ", luxValue);
      } else {
        snprintf(buf, sizeof(buf), "Lux : No Sensor ");
      }
      break;
    case 6:
      snprintf(buf, sizeof(buf), "Air :%5.1f%%      ", waterLevel);
      break;
    default:
      snprintf(buf, sizeof(buf), "                ");
      break;
  }
  lcd.print(buf);
}

void eksekusiPompa() {
  digitalWrite(PUMP_TOREN,   pumpToren   ? LOW : HIGH);
  digitalWrite(PUMP_IRIGASI, pumpIrigasi ? LOW : HIGH);
  digitalWrite(PUMP_DOSING,  pumpDosing  ? LOW : HIGH);

  digitalWrite(PUMP_PESTISIDA,   pumpPestisida   ? LOW : HIGH);
  digitalWrite(PUMP_PENGEMBUNAN, pumpPengembunan ? LOW : HIGH);
  digitalWrite(RELAY_GROW_LIGHT, relayGrowLight  ? LOW : HIGH);
  digitalWrite(RELAY_KIPAS,      relayKipas      ? LOW : HIGH);
}

void kontrolOtomatis() {
  if (modeToren == "auto") {
    static unsigned long lastTorenChange = 0;
    if (waterLevel < 25 && !pumpToren && millis() - lastTorenChange > 5000) {
      pumpToren = true;
      lastTorenChange = millis();
      Serial.println("💧 AUTO: Pompa Toren ON");
    } else if (waterLevel > 85 && pumpToren && millis() - lastTorenChange > 5000) {
      pumpToren = false;
      lastTorenChange = millis();
      Serial.println("💧 AUTO: Pompa Toren OFF");
    }
  }
}

void kontrolGreenhouse() {
  // ── PENGEMBUNAN ──
  if (modePengembunan == "auto") {
    if (temperature >= setpointTempMist && !pumpPengembunan) {
      pumpPengembunan = true;
      Serial.printf("💦 AUTO: Pengembunan ON (%.1f°C >= %.1f°C)\n",
                    temperature, setpointTempMist);
    } else if (temperature < (setpointTempMist - 1.0f) && pumpPengembunan) {
      pumpPengembunan = false;
      Serial.printf("💦 AUTO: Pengembunan OFF (%.1f°C < %.1f°C)\n",
                    temperature, setpointTempMist - 1.0f);
    }
  }

  // ── KIPAS ──
  // Logika auto TIDAK dijalankan di ESP32 — 100% dikendalikan server
  // Mencegah konflik: ESP32 nyalakan karena suhu, server matikan karena
  // belum sempat update, lalu loop terus (sama seperti kasus grow light)

  // ── GROW LIGHT ──
  // Logika auto TIDAK dijalankan di ESP32 — 100% dikendalikan server

  // ── PESTISIDA ──
  // Tidak ada logika lokal — 100% dikendalikan jadwal server
}

void kirimData() {
  if (WiFi.status() != WL_CONNECTED) return;

  WiFiClientSecure client;
  client.setInsecure();

  HTTPClient http;
  http.begin(client, serverUrl);
  http.addHeader("Content-Type", "application/json");
  http.setTimeout(15000);

  JsonDocument doc;

  doc["soil_moisture"]   = soilMoisture;
  doc["soil_moisture_ph"] = soilMoisturePH; 
  doc["tds"]             = tdsValue;
  doc["water_level"]     = waterLevel;
  doc["pompa_pengisian"] = pumpToren;
  doc["pompa_irigasi"]   = pumpIrigasi;
  doc["pompa_dosing"]    = pumpDosing;

  doc["temperature"]        = temperature;
  doc["humidity"]           = humidity;
  if (luxValue >= 0) {
    doc["lux"] = luxValue;
  }
  doc["pompa_pestisida"]    = pumpPestisida;
  doc["pompa_pengembunan"]  = pumpPengembunan;
  doc["grow_light"]         = relayGrowLight;
  doc["kipas"]              = relayKipas;

  String jsonString;
  serializeJson(doc, jsonString);

  // Feed watchdog sebelum HTTP POST yang bisa blocking 1-15 detik
  esp_task_wdt_reset();
  yield();
  int httpCode = http.POST(jsonString);
  esp_task_wdt_reset(); // reset lagi setelah HTTP selesai
  yield();

  if (httpCode == HTTP_CODE_OK) {
    String response = http.getString();
    Serial.print("RESPONSE: ");
    Serial.println(response);

    JsonDocument resDoc;
    deserializeJson(resDoc, response);

    if (resDoc["mode_toren"])   modeToren   = resDoc["mode_toren"].as<String>();
    if (resDoc["mode_irigasi"]) modeIrigasi = resDoc["mode_irigasi"].as<String>();
    if (resDoc["mode_dosing"])  modeDosing  = resDoc["mode_dosing"].as<String>();

    if (resDoc["soil_min"]) target_soil_min = resDoc["soil_min"];
    if (resDoc["soil_max"]) target_soil_max = resDoc["soil_max"];

    if (resDoc["pump_toren"]) {
      bool newState = resDoc["pump_toren"].as<String>() == "on";
      if (newState != pumpToren) {
        pumpToren = newState;
        Serial.printf("📱 Pompa Toren: %s\n", pumpToren ? "ON" : "OFF");
      }
    }
    if (resDoc["pump_irigasi"]) {
      bool newState = resDoc["pump_irigasi"].as<String>() == "on";
      if (newState != pumpIrigasi) {
        pumpIrigasi = newState;
        Serial.printf("📱 Pompa Irigasi: %s\n", pumpIrigasi ? "ON" : "OFF");
      }
    }
    if (resDoc["pump_dosing"]) {
      bool newState = resDoc["pump_dosing"].as<String>() == "on";
      if (newState != pumpDosing) {
        pumpDosing = newState;
        Serial.printf("📱 Pompa Dosing: %s\n", pumpDosing ? "ON" : "OFF");
      }
    }

    if (!resDoc["mode_pestisida"].isNull())
      modePestisida = resDoc["mode_pestisida"].as<String>();
    if (!resDoc["mode_pengembunan"].isNull()) {
      modePengembunan = resDoc["mode_pengembunan"].as<String>();
      modeKipas       = resDoc["mode_pengembunan"].as<String>();
    }
    if (!resDoc["mode_growlight"].isNull())
      modeGrowlight = resDoc["mode_growlight"].as<String>();

    if (!resDoc["temp_fan"].isNull())   setpointTempFan   = resDoc["temp_fan"];
    if (!resDoc["temp_mist"].isNull())  setpointTempMist  = resDoc["temp_mist"];
    if (!resDoc["target_lux"].isNull()) setpointTargetLux = resDoc["target_lux"];

    if (!resDoc["kipas"].isNull()) {
      bool s = resDoc["kipas"].as<String>() == "on";
      if (s != relayKipas) {
        relayKipas = s;
        Serial.printf("📱 Kipas: %s\n", relayKipas ? "ON" : "OFF");
      }
    }
    if (!resDoc["pump_pengembunan"].isNull()) {
      bool s = resDoc["pump_pengembunan"].as<String>() == "on";
      if (s != pumpPengembunan) {
        pumpPengembunan = s;
        Serial.printf("📱 Pengembunan: %s\n", pumpPengembunan ? "ON" : "OFF");
      }
    }
    if (!resDoc["grow_light"].isNull()) {
      bool s = resDoc["grow_light"].as<String>() == "on";
      if (s != relayGrowLight) {
        relayGrowLight = s;
        Serial.printf("📱 Grow Light: %s\n", relayGrowLight ? "ON" : "OFF");
      }
    }
    if (!resDoc["pump_pestisida"].isNull()) {
      bool s = resDoc["pump_pestisida"].as<String>() == "on";
      if (s != pumpPestisida) {
        pumpPestisida = s;
        Serial.printf("📱 Pestisida: %s\n", pumpPestisida ? "ON" : "OFF");
      }
    }

  } else {
    Serial.printf("❌ Gagal, HTTP: %d\n", httpCode);
  }

  http.end();
}

// ── Timer untuk LCD update ──
unsigned long lastLcdUpdate = 0;

void loop() {
  unsigned long now = millis();

  // Baca sensor setiap 2 detik
  if (now - lastSensor >= 2000) {
    lastSensor = now;
    bacaSensor();
    kontrolOtomatis();
    kontrolGreenhouse();
    eksekusiPompa();
  }

  // Kirim data ke server setiap 10 detik
  if (now - lastSend >= 10000) {
    lastSend = now;
    kirimData();
    eksekusiPompa();
  }

  // Update LCD setiap 500ms saja — bukan tiap 50ms
  // I2C LCD lambat, terlalu sering panggil bisa sebabkan watchdog
  if (now - lastLcdUpdate >= 500) {
    lastLcdUpdate = now;
    updateLCD();
  }

  yield();    // feed watchdog
  delay(10);  // lebih kecil dari 50ms, lebih sering feed watchdog
}