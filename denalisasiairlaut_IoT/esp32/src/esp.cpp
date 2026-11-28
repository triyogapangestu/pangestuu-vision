#include <Arduino.h>
#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <HTTPClient.h>
#include <OneWire.h>
#include <DallasTemperature.h>
#include "HX711.h"
#include <PZEM004Tv30.h>
#include <ArduinoJson.h>
#include <cstring>
#include <Wire.h>
#include <BH1750.h>

// ================================================================
// 1. KONFIGURASI
// ================================================================

const char* ssid      = "TA desalinasi";
const char* password  = "45454545";

const char* SERVER_HOST = "wahyudesalinasi27.pythonanywhere.com";

String baseUrl() { return "https://" + String(SERVER_HOST); }
String dataUrl()        { return baseUrl() + "/api/data"; }
String controlReadUrl() { return baseUrl() + "/api/control/read"; }
String controlDoneUrl() { return baseUrl() + "/api/control/done"; }
String modeUrl()        { return baseUrl() + "/api/mode"; }

// ===== GANTI dengan token yang SAMA PERSIS dengan API_TOKEN di WSGI PythonAnywhere =====
const char* apiToken = "desal2026token9x7k2m";

const uint16_t HTTP_TIMEOUT_MS = 3000;

// ===== CLIENT TLS UNTUK HTTPS (dipakai bergantian oleh semua fungsi HTTP) =====
WiFiClientSecure secureClient;

// ================================================================
// 2. PIN DEFINISI
// ================================================================

#define PIN_POMPA       4
#define PIN_SOLENOID    14
#define PIN_ULTRA_RX    18
#define PIN_ULTRA_TX    5

#define PIN_LOADCELL_SCK  12
#define PIN_LOADCELL_DOUT 13
#define PIN_DIMMER_PWM  15
#define PIN_ZC          22
#define PIN_PZEM_RX     16
#define PIN_PZEM_TX     17
#define PIN_DS1         25
#define PIN_DS2         26
#define PIN_DS3         27
#define PIN_PH          32
#define PIN_TDS         34
#define PIN_TURBIDITY   35

#define RELAY_ON   LOW
#define RELAY_OFF  HIGH

#define PIN_POMPA2       33
// ================================================================
// 3. PARAMETER
// ================================================================

const float KETINGGIAN_FULL  = 6.5;
const float KETINGGIAN_BUANG = 4.0;
const float KETINGGIAN_HABIS = 1.0;
const float TARGET_SUHU      = 70.0;
const float BATAS_TURUN      = 60.0;
const float OVERHEAT         = 73.0;

const float MIN_LEVEL_FOR_HEATER = 3.0;

const int TEGANGAN_MAX       = 190;
const int TEGANGAN_STABIL    = 160;

const unsigned long WAKTU_CUCI        = 10000;
const unsigned long WAKTU_DESALINASI  = 1800000;
const unsigned long WAKTU_JEDA_RESET  = 2000;

const unsigned long INTERVAL_SENSOR   = 2000;
const unsigned long INTERVAL_KIRIM    = 5000;
const unsigned long INTERVAL_KONTROL  = 1000;


const float JARAK_SENSOR_KE_DASAR = 16.5;


const float OFFSET_ULTRASONIK = 0.0;

// ================================================================
// 4. OBJEK SENSOR
// ================================================================

OneWire oneWire1(PIN_DS1);
OneWire oneWire2(PIN_DS2);
OneWire oneWire3(PIN_DS3);

DallasTemperature ds18b20_1(&oneWire1);
DallasTemperature ds18b20_2(&oneWire2);
DallasTemperature ds18b20_3(&oneWire3);

HX711 loadCell;
PZEM004Tv30 pzem(Serial2, PIN_PZEM_RX, PIN_PZEM_TX);

// ================================================================
// 5. VARIABEL
// ================================================================

float suhuAirLaut   = 0.0;
float suhuWadah     = 0.0;
float suhuAirHasil  = 0.0;
float tdsValue      = 0.0;
float phValue       = 0.0;
float turbidityValue = 0.0;
float beratAirHasil = 0.0;
float ketinggian    = 0.0;
float tegangan = 0.0;
float arus = 0.0;
float dayaHeater = 0.0;
int   dimmerLevel   = 0;

bool statusPompa    = false;
bool statusHeater   = false;
bool statusSolenoid = false;

float luxValue = 1.4;
bool statusPompa2 = false;
BH1750 lightMeter;

// ================================================================
// 6. STATE MACHINE
// ================================================================

enum State {
    S_IDLE = 0,
    S_ISI,
    S_PANAS,
    S_DESALINASI,
    S_TUNGGU_3CM,
    S_BUANG,
    S_CUCI
};

State currentState = S_IDLE;

// ================================================================
// 7. VARIABEL KONTROL DARI DASHBOARD
// ================================================================

String modeSistem = "AUTO";
bool sistemBerjalan = false;
bool sistemDihentikan = false;

bool resetSedangBerjalan = false;
unsigned long timerJedaReset = 0;

// ================================================================
// 8. TIMER
// ================================================================

unsigned long timerSensor   = 0;
unsigned long timerDimmer   = 0;
unsigned long timerKirim    = 0;
unsigned long timerKontrol  = 0;
unsigned long timerWiFi     = 0;

unsigned long waktuMulaiDesalinasi = 0;
unsigned long waktuMulaiCuci       = 0;

// ================================================================
// 9. FUNGSI DEKLARASI
// ================================================================

void setupHardware();
void bacaSemuaSensor();
void bacaSuhu();
void bacaUltrasonik();
void bacaPZEM();
void bacaKualitasAir();
void bacaLoadCell();
void bacaLux();  
void setDimmer(int level);
void kontrolDimmer();
void jalankanState();
void printState();
const char* getStateName();

void kirimDataKeServer();
void bacaPerintahDariServer();
void bacaPerintahPompa2(); 
void bacaModeDariServer();
void hapusPerintah();
void reconnectWiFi();
void prosesJedaReset();

void matikanSemua();

// ================================================================
// 10. SETUP
// ================================================================

void setup() {
    Serial.begin(115200);
    delay(1000);

    Serial.println("\n========================================");
    Serial.println("🌊 DESALINASI AIR LAUT - VERSI DIPERBAIKI (R3)");
    Serial.println("========================================");

    setupHardware();
    bacaModeDariServer();

    currentState = S_IDLE;
    sistemBerjalan = false;
    printState();
}

// ================================================================
// 11. SETUP HARDWARE
// ================================================================

void setupHardware() {
    WiFi.begin(ssid, password);
    Serial.print("📡 WiFi");
    int c = 0;
    while (WiFi.status() != WL_CONNECTED && c < 30) {
        delay(500);
        Serial.print(".");
        c++;
    }
    Serial.println(WiFi.status() == WL_CONNECTED ? " ✅" : " ❌");
    if (WiFi.status() == WL_CONNECTED) {
        Serial.print("   IP: ");
        Serial.println(WiFi.localIP());
    }

    // ===== SETUP TLS UNTUK HTTPS (PythonAnywhere hanya menyediakan HTTPS) =====
    secureClient.setInsecure();
    Serial.println("✅ TLS client (secureClient) siap untuk HTTPS");

    pinMode(PIN_POMPA, OUTPUT);
    pinMode(PIN_SOLENOID, OUTPUT);
    digitalWrite(PIN_POMPA, RELAY_OFF);
    digitalWrite(PIN_SOLENOID, RELAY_OFF);
    Serial.println("✅ Relay siap (state awal: OFF)");

    ds18b20_1.begin();
    ds18b20_2.begin();
    ds18b20_3.begin();
    ds18b20_1.setResolution(12);
    ds18b20_2.setResolution(12);
    ds18b20_3.setResolution(12);
    Serial.println("✅ 3 DS18B20 siap");

    loadCell.begin(PIN_LOADCELL_DOUT, PIN_LOADCELL_SCK);
    loadCell.set_scale(100.0f);
    loadCell.tare(20);
    Serial.println("✅ Load Cell siap (kalibrasi: 100.0)");

    Serial2.begin(9600, SERIAL_8N1, PIN_PZEM_RX, PIN_PZEM_TX);
    Serial.println("✅ PZEM siap");

   
    Serial1.begin(9600, SERIAL_8N1, PIN_ULTRA_RX, PIN_ULTRA_TX);
    delay(50);
    Serial1.write(0x55); // trigger pembacaan pertama
    Serial.println("✅ Ultrasonik A02YYUW (UART) siap");

    pinMode(PIN_DIMMER_PWM, OUTPUT);
    ledcSetup(0, 1000, 8);
    ledcAttachPin(PIN_DIMMER_PWM, 0);
    ledcWrite(0, 0);
    Serial.println("✅ Dimmer siap");

    pinMode(PIN_PH, INPUT);
    pinMode(PIN_TDS, INPUT);
    pinMode(PIN_TURBIDITY, INPUT);
    Serial.println("✅ Analog Sensor siap");
      // ===== INISIALISASI BH1750 =====
    Wire.begin();  // SDA=21, SCL=22 (default)
    
    if (!lightMeter.begin()) {
        Serial.println("❌ Gagal menemukan sensor BH1750!");
        luxValue = 0;
    } else {
        Serial.println("✅ BH1750 siap!");
        //lightMeter.configure(BH1750_CONTINUOUS_HIGH_RES_MODE);
    }

    // ===== PIN POMPA 2 =====
    pinMode(PIN_POMPA2, OUTPUT);
    digitalWrite(PIN_POMPA2, RELAY_OFF);
    Serial.println("✅ Pompa 2 siap (GPIO 33)");

    Serial.println("========================================\n");
}


// ================================================================
// 12. LOOP UTAMA
// ================================================================

void loop() {
    unsigned long now = millis();

    if (now - timerSensor >= INTERVAL_SENSOR) {
        timerSensor = now;
        bacaSemuaSensor();
    }

    if (now - timerDimmer >= 500) {
        timerDimmer = now;
        if (modeSistem == "AUTO" && (currentState == S_PANAS || currentState == S_DESALINASI) && sistemBerjalan) {
            kontrolDimmer();
        } else if (modeSistem == "AUTO") {
            setDimmer(0);
        }
    }

    if (now - timerKontrol >= INTERVAL_KONTROL) {
        timerKontrol = now;
        bacaModeDariServer();
        bacaPerintahDariServer();
        bacaPerintahPompa2();
    }

    prosesJedaReset();

    if (modeSistem == "AUTO" && sistemBerjalan && !sistemDihentikan && !resetSedangBerjalan) {
        jalankanState();
    } else if (modeSistem == "AUTO" && sistemDihentikan && !resetSedangBerjalan) {
        matikanSemua();
    }

    if (now - timerKirim >= INTERVAL_KIRIM) {
        timerKirim = now;
        kirimDataKeServer();
    }

    if (WiFi.status() != WL_CONNECTED) {
        if (now - timerWiFi >= 10000) {
            timerWiFi = now;
            reconnectWiFi();
        }
    }
}

// ================================================================
// 13. PROSES JEDA RESET (NON-BLOCKING)
// ================================================================

void prosesJedaReset() {
    if (!resetSedangBerjalan) return;

    if (millis() - timerJedaReset >= WAKTU_JEDA_RESET) {
        resetSedangBerjalan = false;
        sistemBerjalan = true;
        sistemDihentikan = false;
        currentState = S_ISI;
        printState();
        Serial.println("↻ Sistem RESET selesai, mulai isi ulang!");
    }
}

// ================================================================
// 14. BACA SEMUA SENSOR
// ================================================================

void bacaSemuaSensor() {
    bacaSuhu();
    bacaUltrasonik();
    bacaPZEM();
    bacaKualitasAir();
    bacaLoadCell();
    bacaLux();

    Serial.printf("🌡️ Wadah:%.1f Laut:%.1f Hasil:%.1f | 📏 Ketinggian:%.1fcm | ⚖️ Berat:%.1fg | ⚡ %.0fW | 🧪 TDS:%.0f pH:%.2f | State:%s Mode:%s Run:%s\n",
                  suhuWadah, suhuAirLaut, suhuAirHasil, ketinggian, beratAirHasil, dayaHeater,
                  tdsValue, phValue, getStateName(), modeSistem.c_str(),
                  sistemBerjalan ? "YES" : "NO");
}

// ================================================================
// 15. BACA SUHU
// ================================================================

void bacaSuhu() {
    ds18b20_1.requestTemperatures();
    ds18b20_2.requestTemperatures();
    ds18b20_3.requestTemperatures();

    suhuAirLaut = ds18b20_1.getTempCByIndex(0);
    suhuWadah = ds18b20_2.getTempCByIndex(0);
    suhuAirHasil = ds18b20_3.getTempCByIndex(0);

    if (suhuAirLaut == DEVICE_DISCONNECTED_C) suhuAirLaut = -100;
    if (suhuWadah == DEVICE_DISCONNECTED_C) suhuWadah = -100;
    if (suhuAirHasil == DEVICE_DISCONNECTED_C) suhuAirHasil = -100;
}

// ================================================================
// 16. BACA ULTRASONIK 
// ================================================================


void bacaUltrasonik() {
    static uint8_t buf[4];
    static uint8_t idx = 0;

    bool adaFrameBaru = false;
    uint16_t jarakMM = 0;

    // 1. Proses semua byte yang sudah masuk ke buffer sejak trigger terakhir
    while (Serial1.available()) {
        uint8_t b = Serial1.read();

        if (idx == 0) {
            if (b == 0xFF) {
                buf[idx++] = b;
            }
            // byte selain 0xFF dibuang selama masih mencari header
        } else {
            buf[idx++] = b;
            if (idx >= 4) {
                uint8_t checksum = (uint8_t)(buf[0] + buf[1] + buf[2]);
                if (checksum == buf[3]) {
                    jarakMM = (uint16_t(buf[1]) << 8) | buf[2];
                    adaFrameBaru = true;
                }
                idx = 0; // reset, siap tangkap frame berikutnya
            }
        }
    }

    if (adaFrameBaru) {
        float jarakTerukur = (jarakMM / 10.0) + OFFSET_ULTRASONIK; // mm -> cm

        ketinggian = JARAK_SENSOR_KE_DASAR - jarakTerukur;

        
        if (ketinggian < 0) ketinggian = 0;
    }

   
    Serial1.write(0x55);
}

// ================================================================
// 17. BACA PZEM
// ================================================================

void bacaPZEM() {
    tegangan = pzem.voltage();
    arus = pzem.current();
    dayaHeater = pzem.power();

    if (isnan(tegangan)) tegangan = 0;
    if (isnan(arus)) arus = 0;
    if (isnan(dayaHeater)) dayaHeater = 0;
}

// ================================================================
// 18. BACA KUALITAS AIR
// ================================================================

void bacaKualitasAir() {
    // ===== TDS =====
    int tdsRaw = analogRead(PIN_TDS);
    float tdsVoltage = (tdsRaw / 4095.0) * 3.3;
    float calibration_factor = 0.1920;  // 
    float tds = tdsVoltage * 1000 * calibration_factor;
    
    if (tds < 0) tds = 0;
    if (tds > 5000) tds = 5000;
    tdsValue = tds;

    int phRaw = analogRead(PIN_PH);
    float phVoltage = (phRaw / 4095.0) * 3.3;
    phValue = 7.0 - (phVoltage - 2.5) / 0.2;
    if (phValue < 0) phValue = 0;
    if (phValue > 14) phValue = 14;

    int turbRaw = analogRead(PIN_TURBIDITY);    
    float slope = -0.351;
    float intercept = 660.2;
    float turb = (turbRaw * slope) + intercept;
    
    if (turb < 0) turb = 0;
    if (turb > 100) turb = 100;
    turbidityValue = turb;
}

// ================================================================
// 19. BACA LOAD CELL (dengan filter median 5-sampel)
// ================================================================

void bacaLoadCell() {
    if (!loadCell.is_ready()) return;

    float sampelBaru = loadCell.get_units(10);
    if (sampelBaru < 0) sampelBaru = 0;

    static float bufferBerat[5] = {0, 0, 0, 0, 0};
    static int indeksBuffer = 0;

    bufferBerat[indeksBuffer] = sampelBaru;
    indeksBuffer = (indeksBuffer + 1) % 5;

    float urutSementara[5];
    memcpy(urutSementara, bufferBerat, sizeof(urutSementara));
    for (int i = 0; i < 4; i++) {
        for (int j = 0; j < 4 - i; j++) {
            if (urutSementara[j] > urutSementara[j + 1]) {
                float tmp = urutSementara[j];
                urutSementara[j] = urutSementara[j + 1];
                urutSementara[j + 1] = tmp;
            }
        }
    }

    beratAirHasil = urutSementara[2] - 40; // median
     if (beratAirHasil < 3) {
        beratAirHasil = 0;
    }
}

// ================================================================
// BACA LUX (BH1750) - SDA=21, SCL=22
// ================================================================

void bacaLux() {
    if (!lightMeter.measurementReady()) {
        return;
    }
    
    float lux = lightMeter.readLightLevel();
    
    if (lux > 0) {
        luxValue = lux;
    } else {
        luxValue = 0;
    }
    
    if (luxValue > 54990) luxValue = 54990;
} 
 
// ================================================================
// 20. SET DIMMER
// ================================================================

void setDimmer(int level) {
    if (level < 0) level = 0;
    if (level > 100) level = 100;

    int pwm = map(level, 0, 100, 0, 255);
    ledcWrite(0, pwm);
    dimmerLevel = level;
    statusHeater = (level > 0);
}

// ================================================================
// 21. KONTROL DIMMER (hanya dipanggil saat mode AUTO)
// ================================================================

void kontrolDimmer() {
    if (suhuWadah == -100 || suhuWadah == DEVICE_DISCONNECTED_C) {
        setDimmer(0);
        return;
    }

    
    if (ketinggian < MIN_LEVEL_FOR_HEATER) {
        setDimmer(0);
        return;
    }

    float levelMax = (TEGANGAN_MAX / 220.0) * 100.0;
    float levelStabil = (TEGANGAN_STABIL / 220.0) * 100.0;
    float level = 0;

    if (suhuWadah < BATAS_TURUN) {
        level = levelMax;
    } else if (suhuWadah >= BATAS_TURUN && suhuWadah < TARGET_SUHU) {
        float progress = (suhuWadah - BATAS_TURUN) / (TARGET_SUHU - BATAS_TURUN);
        level = levelMax - (progress * (levelMax - levelStabil));
    } else if (suhuWadah >= TARGET_SUHU && suhuWadah < OVERHEAT) {
        level = levelStabil;
    } else {
        level = levelStabil - ((suhuWadah - TARGET_SUHU) * 15);
        if (level < 0) level = 0;
    }

    if (level < 0) level = 0;
    if (level > 100) level = 100;

    setDimmer((int)level);
}

// ================================================================
// 22. GET STATE NAME
// ================================================================

const char* getStateName() {
    const char* nama[] = {"IDLE", "ISI", "PANAS", "DESALINASI", "TUNGGU", "BUANG", "CUCI"};
    return nama[currentState];
}

void printState() {
    Serial.printf("📍 STATE: %s\n", getStateName());
}

// ================================================================
// 23. MATIKAN SEMUA AKTUATOR
// ================================================================

void matikanSemua() {
    digitalWrite(PIN_POMPA, RELAY_OFF);
    digitalWrite(PIN_SOLENOID, RELAY_OFF);
    setDimmer(0);
    statusPompa = false;
    statusHeater = false;
    statusSolenoid = false;
}

// ================================================================
// 24. STATE MACHINE (hanya berjalan kalau mode == AUTO, dijaga di loop())
// ================================================================

void jalankanState() {
    unsigned long elapsed = 0;

    switch (currentState) {

        case S_IDLE:
            matikanSemua();
            break;

        case S_ISI:
            digitalWrite(PIN_POMPA, RELAY_ON);
            statusPompa = true;
            setDimmer(0);
            digitalWrite(PIN_SOLENOID, RELAY_OFF);
            statusSolenoid = false;

            if (ketinggian >= KETINGGIAN_FULL && ketinggian > 0) {
                digitalWrite(PIN_POMPA, RELAY_OFF);
                statusPompa = false;
                currentState = S_PANAS;
                printState();
            }
            break;

        case S_PANAS:
            digitalWrite(PIN_POMPA, RELAY_OFF);
            statusPompa = false;
            digitalWrite(PIN_SOLENOID, RELAY_OFF);
            statusSolenoid = false;

            if (suhuWadah >= TARGET_SUHU) {
                currentState = S_DESALINASI;
                waktuMulaiDesalinasi = millis();
                printState();
            }

            if (suhuWadah > OVERHEAT) {
                Serial.printf("⚠️ OVERHEAT! Suhu: %.1f °C\n", suhuWadah);
                setDimmer(0);
            }
            break;

        case S_DESALINASI:
            digitalWrite(PIN_POMPA, RELAY_OFF);
            statusPompa = false;
            digitalWrite(PIN_SOLENOID, RELAY_OFF);
            statusSolenoid = false;

            elapsed = (millis() - waktuMulaiDesalinasi) / 1000;
            if (millis() - waktuMulaiDesalinasi >= WAKTU_DESALINASI) {
                currentState = S_TUNGGU_3CM;
                printState();
            }
            break;

        case S_TUNGGU_3CM:
            digitalWrite(PIN_POMPA, RELAY_OFF);
            statusPompa = false;
            setDimmer(0);
            digitalWrite(PIN_SOLENOID, RELAY_OFF);
            statusSolenoid = false;

            if (ketinggian <= KETINGGIAN_BUANG && ketinggian > 0) {
                currentState = S_BUANG;
                printState();
            }
            break;

        case S_BUANG:
            digitalWrite(PIN_POMPA, RELAY_OFF);
            statusPompa = false;
            setDimmer(0);
            digitalWrite(PIN_SOLENOID, RELAY_ON);
            statusSolenoid = true;

            if (ketinggian < KETINGGIAN_HABIS && ketinggian > 0) {
                digitalWrite(PIN_SOLENOID, RELAY_OFF);
                statusSolenoid = false;
                currentState = S_CUCI;
                waktuMulaiCuci = millis();
                printState();
            }
            break;

        case S_CUCI:
            digitalWrite(PIN_POMPA, RELAY_ON);
            statusPompa = true;
            digitalWrite(PIN_SOLENOID, RELAY_ON);
            statusSolenoid = true;
            setDimmer(0);

            elapsed = (millis() - waktuMulaiCuci) / 1000;
            if (millis() - waktuMulaiCuci >= WAKTU_CUCI) {
                digitalWrite(PIN_SOLENOID, RELAY_OFF);
                statusSolenoid = false;
                currentState = S_ISI;
                printState();
                Serial.println("✅ Cuci selesai! Lanjut mengisi...");
            }
            break;

        default:
            currentState = S_IDLE;
            printState();
            break;
    }
}

// ================================================================
// 25. BACA MODE DARI SERVER
// ================================================================

void bacaModeDariServer() {
    if (WiFi.status() != WL_CONNECTED) return;

    HTTPClient http;
    http.begin(secureClient, modeUrl());
    http.addHeader("X-API-Key", apiToken);
    http.setTimeout(HTTP_TIMEOUT_MS);
    int httpCode = http.GET();

    if (httpCode == 200) {
        String payload = http.getString();
        StaticJsonDocument<256> doc;
        DeserializationError err = deserializeJson(doc, payload);
        if (!err && doc.containsKey("mode")) {
            String newMode = doc["mode"].as<String>();
            if (newMode != modeSistem) {
                Serial.printf("📌 Mode berubah: %s -> %s\n", modeSistem.c_str(), newMode.c_str());
                modeSistem = newMode;
                if (modeSistem == "MANUAL") {
                    matikanSemua();
                }
            }
        } else if (err) {
            Serial.printf("⚠️ Gagal parsing JSON mode: %s\n", err.c_str());
        }
    } else if (httpCode > 0) {
        Serial.printf("⚠️ /api/mode HTTP %d (cek token/koneksi)\n", httpCode);
    } else {
        Serial.printf("⚠️ /api/mode gagal konek, kode: %d\n", httpCode);
    }
    http.end();
}

// ================================================================
// 26. BACA PERINTAH DARI SERVER
// ================================================================

void bacaPerintahDariServer() {
    if (WiFi.status() != WL_CONNECTED) {
        Serial.println("⚠️ WiFi tidak terhubung!");
        return;
    }

    HTTPClient http;
    http.begin(secureClient, controlReadUrl());
    http.addHeader("X-API-Key", apiToken);
    http.setTimeout(HTTP_TIMEOUT_MS);
    int httpCode = http.GET();

    if (httpCode != 200) {
        if (httpCode > 0) {
            Serial.printf("⚠️ /api/control/read HTTP %d (cek token/koneksi)\n", httpCode);
        } else {
            Serial.printf("❌ Gagal baca perintah, kode: %d\n", httpCode);
        }
        http.end();
        return;
    }

    String payload = http.getString();
    http.end();

    StaticJsonDocument<256> doc;
    DeserializationError err = deserializeJson(doc, payload);
    if (err || !doc.containsKey("actuator")) {
        return;
    }

    String actuator = doc["actuator"].as<String>();
    int state = doc["state"] | 0;

    if (actuator == "start") {
        Serial.println("📥 Perintah: START");
        if (!sistemBerjalan) {
            sistemBerjalan = true;
            sistemDihentikan = false;
            currentState = S_ISI;
            printState();
            Serial.println("✅ Sistem START!");
        } else {
            Serial.println("ℹ️ Sistem sudah berjalan, START diabaikan.");
        }
        hapusPerintah();
        return;
    }

    if (actuator == "stop") {
        Serial.println("📥 Perintah: STOP");
        if (sistemBerjalan) {
            sistemBerjalan = false;
            sistemDihentikan = true;
            matikanSemua();
            currentState = S_IDLE;
            printState();
            Serial.println("⏹ Sistem STOP!");
        }
        hapusPerintah();
        return;
    }

    if (actuator == "reset") {
        Serial.println("📥 Perintah: RESET");
        sistemBerjalan = false;
        sistemDihentikan = true;
        resetSedangBerjalan = true;
        timerJedaReset = millis();
        matikanSemua();
        currentState = S_IDLE;
        printState();
        Serial.println("↻ RESET dimulai, tunggu jeda...");
        hapusPerintah();
        return;
    }

    if (modeSistem != "MANUAL") {
        if (actuator == "pompa" || actuator == "heater" || actuator == "solenoid") {
            Serial.printf("🚫 Perintah manual '%s' diabaikan, mode masih AUTO\n", actuator.c_str());
            hapusPerintah();
        }
        return;
    }

    if (actuator == "pompa") {
        digitalWrite(PIN_POMPA, state ? RELAY_ON : RELAY_OFF);
        statusPompa = state;
        Serial.printf("📥 Pompa → %s\n", state ? "ON" : "OFF");
        hapusPerintah();
        return;
    }

    if (actuator == "heater") {
        if (state) {
            if (ketinggian <= 0 || ketinggian < MIN_LEVEL_FOR_HEATER) {
                Serial.printf("🚫 Heater manual DITOLAK: level air %.1f cm < %.1f cm\n",
                              ketinggian, MIN_LEVEL_FOR_HEATER);
                hapusPerintah();
                return;
            }
            setDimmer(50);
            Serial.println("📥 Heater → ON");
        } else {
            setDimmer(0);
            Serial.println("📥 Heater → OFF");
        }
        hapusPerintah();
        return;
    }

    if (actuator == "solenoid") {
        digitalWrite(PIN_SOLENOID, state ? RELAY_ON : RELAY_OFF);
        statusSolenoid = state;
        Serial.printf("📥 Solenoid → %s\n", state ? "BUKA" : "TUTUP");
        hapusPerintah();
        return;
    }
}

// ================================================================
// BACA PERINTAH POMPA 2 (BERDIRI SENDIRI)
// ================================================================

void bacaPerintahPompa2() {
    if (WiFi.status() != WL_CONNECTED) return;

    HTTPClient http;
    http.begin(secureClient, baseUrl() + "/api/control/pompa2/read");
    http.addHeader("X-API-Key", apiToken);
    http.setTimeout(HTTP_TIMEOUT_MS);
    int httpCode = http.GET();

    if (httpCode == 200) {
        String payload = http.getString();
        StaticJsonDocument<128> doc;
        DeserializationError err = deserializeJson(doc, payload);
        if (!err && doc.containsKey("state")) {
            int state = doc["state"];
            digitalWrite(PIN_POMPA2, state ? RELAY_ON : RELAY_OFF);
            statusPompa2 = state;
            Serial.printf("📥 Pompa2 → %s\n", state ? "ON" : "OFF");
            http.end();

            http.begin(secureClient, baseUrl() + "/api/control/pompa2/done");
            http.addHeader("X-API-Key", apiToken);
            http.POST("{}");
            http.end();
            return;
        }
    }
    http.end();
}

// ================================================================
// 27. HAPUS PERINTAH
// ================================================================

void hapusPerintah() {
    HTTPClient http;
    http.begin(secureClient, controlDoneUrl());
    http.addHeader("Content-Type", "application/json");
    http.addHeader("X-API-Key", apiToken);
    http.setTimeout(HTTP_TIMEOUT_MS);
    int httpCode = http.POST("{}");
    if (httpCode != 200) {
        Serial.printf("⚠️ Gagal hapus perintah, HTTP %d\n", httpCode);
    }
    http.end();
}

// ================================================================
// 28. KIRIM DATA KE SERVER
// ================================================================

void kirimDataKeServer() {
    if (WiFi.status() != WL_CONNECTED) {
        Serial.println("⚠️ WiFi tidak terhubung!");
        return;
    }

    Serial.print("📤 Mengirim data ke: ");
    Serial.println(dataUrl());

    StaticJsonDocument<512> doc;
    doc["suhu_air_laut"] = suhuAirLaut;
    doc["suhu_wadah"] = suhuWadah;
    doc["suhu_air_hasil"] = suhuAirHasil;
    doc["tds"] = tdsValue;
    doc["ph"] = phValue;
    doc["turbidity"] = turbidityValue;
    doc["berat_air_hasil"] = beratAirHasil;
    doc["ketinggian"] = ketinggian;
    doc["tegangan"] = tegangan;
    doc["arus"] = arus;
    doc["daya"] = dayaHeater;
    doc["dimmer_level"] = dimmerLevel;
    doc["lux"] = luxValue;
    doc["status_pompa"] = statusPompa ? 1 : 0;
    doc["status_pompa2"] = statusPompa2 ? 1 : 0;
    doc["status_heater"] = statusHeater ? 1 : 0;
    doc["status_solenoid"] = statusSolenoid ? 1 : 0;
    doc["state"] = (int)currentState;

    String payload;
    serializeJson(doc, payload);

    Serial.print("📦 Payload: ");
    Serial.println(payload);

    HTTPClient http;
    http.begin(secureClient, dataUrl());
    http.addHeader("Content-Type", "application/json");
    http.addHeader("X-API-Key", apiToken);
    http.setTimeout(HTTP_TIMEOUT_MS);
    
    int httpCode = http.POST(payload);
    
    Serial.printf("📊 HTTP Response Code: %d\n", httpCode);
    
    if (httpCode > 0) {
        String response = http.getString();
        Serial.print("📨 Server response: ");
        Serial.println(response);
    } else {
        Serial.printf("❌ Gagal konek, error: %d\n", httpCode);
    }
    
    http.end();
}


// ================================================================
// 29. RECONNECT WiFi
// ================================================================

void reconnectWiFi() {
    Serial.println("📡 Reconnecting WiFi...");
    WiFi.disconnect();
    WiFi.begin(ssid, password);

    int c = 0;
    while (WiFi.status() != WL_CONNECTED && c < 20) {
        delay(500);
        Serial.print(".");
        c++;
    }
    Serial.println(WiFi.status() == WL_CONNECTED ? " ✅" : " ❌");
}

// ================================================================
// AKHIR PROGRAM
// ================================================================