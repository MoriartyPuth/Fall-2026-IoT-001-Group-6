# Lab 5: Smart RFID System with Cloud & SD Logging

ESP32 (MicroPython) reads an RFID card with the RC522, matches the UID against a student list, and gives buzzer feedback. Valid scans are logged to an SD card as CSV and sent to Google Firestore.

```
RFID card -> RC522 -> ESP32 (UID match) -> buzzer
                                        -> SD card  /sd/attendance.csv
                                        -> HTTPS POST -> Firestore (rfid_logs)
```

## Equipment
- ESP32 development board (MicroPython firmware flashed)
- RFID-RC522 reader and RFID cards/tags
- Micro SD card module and SD card (FAT32)
- Buzzer module
- Breadboard and jumper wires
- USB cable and laptop with Thonny
- Wi-Fi access and a Firebase project with Firestore

## Wiring

<img width="823" height="441" alt="Screenshot 2026-11-27 at 3 37 49 in the afternoon" src="https://github.com/user-attachments/assets/1bb45065-c9da-4215-b84e-89619c9018b6" />


| Module | Pins | ESP32 |
|--------|------|-------|
| RC522 | 3.3V / RST / GND / MISO / MOSI / SCK / SDA (CS) | 3.3V / D22 / GND / D19 / D23 / D18 / D16 |
| SD card | CS / SCK / MOSI / MISO / VCC / GND | D13 / D14 / D15 / D2 / 5V / GND |
| Buzzer | S / + / – | D4 / 5V / GND |

The RC522 must stay on 3.3V; 5V will burn the reader. The RC522 uses hardware SPI 1 and the SD card uses SoftSPI, so the two SPI devices don't share a bus.

## Files

| Path | Description |
|------|-------------|
| `main.py` | MicroPython program: WiFi, NTP time, SD logging, RC522 scan loop, Firestore upload |
| `config.example.py` | Wi-Fi name/password and Firebase project ID. Copy it to `config.py` |
| `lib/mfrc522.py` | RC522 driver (request + anticollision to read the UID) |
| `lib/sdcard.py` | SD card driver over SPI (micropython-lib) |
| `docs/flowchart.png` | System flowchart (`docs/flowchart.mmd` is the Mermaid source) |
| `evidence/` | CSV file, Firestore screenshot and demo video |

## Setup Instructions

### 1. Firestore
- Create a project in the [Firebase console](https://console.firebase.google.com).
- Build → Firestore Database → Create database → **Start in test mode**.
- Copy the **Project ID** from Project settings → General.

### 2. ESP32
- Install MicroPython on the ESP32.
- Copy `config.example.py` to `config.py` and set the Wi-Fi name, password and Firebase project ID.
- Format the SD card as FAT32 and insert it.
- Upload the drivers to `/lib` and `config.py` + `main.py` to `/`:
```bash
mpremote fs mkdir :lib
mpremote fs cp lib/mfrc522.py lib/sdcard.py :lib/
mpremote fs cp config.py main.py :
mpremote reset
```
- Tap each card once. The serial monitor prints `UID: ...`. Put each UID in the `STUDENTS` dictionary in `main.py` with the student's name, ID and major, then upload `main.py` again.
- Settings at the top of `main.py`: `ENABLE_WIFI = False` or `ENABLE_SD = False` tests the reader without WiFi or without the SD card.

## System Logic
<img src="docs/flowchart.png" alt="Flowchart" width="1000" />

At boot the ESP32 connects to Wi-Fi, syncs the clock from NTP, mounts the SD card (writing the CSV header if the file is new) and starts the RC522. Then it loops:
1. **Read UID:** `request(REQIDL)` detects a card, `anticoll()` returns the raw UID bytes, which are joined into a decimal string.
2. **Match UID:** look the UID up in `STUDENTS`. Found → valid student, not found → unknown card.
3. **Datetime:** UTC from the RTC + 7 h (Cambodia), formatted as `YYYY-MM-DD HH:MM:SS`.
4. **Valid card:** buzzer 0.3 s → append `UID,Name,StudentID,Major,DateTime` to `/sd/attendance.csv` → POST to Firestore (reconnects Wi-Fi first if needed).
5. **Unknown card:** buzzer 3 s, print `Unknown Card`, nothing is saved or sent.
6. Wait 1 s to avoid reading the same tap twice.

Firestore document sent to `POST https://firestore.googleapis.com/v1/projects/<project-id>/databases/(default)/documents/rfid_logs`:
```json
{
  "fields": {
    "uid":        {"stringValue": "10717516011523"},
    "name":       {"stringValue": "Student Name"},
    "student_id": {"stringValue": "S001"},
    "major":      {"stringValue": "Major"},
    "datetime":   {"stringValue": "2026-11-27 14:30:00"}
  }
}
```

## Task 1 : Read UID from RFID Card
- Detect the card and retrieve its unique ID (UID).

## Task 2 : Match UID with Student Database
- Compare the UID with the predefined `STUDENTS` data.
- Found → valid student. Not found → unknown card.

## Task 3 : Generate Current Datetime
- Format: `YYYY-MM-DD HH:MM:SS` (NTP time, UTC+7).

## Task 4 : Valid UID → Buzzer, SD Card and Firestore
- Buzzer 0.3 s.
- Save to SD card (CSV): `UID, Name, StudentID, Major, DateTime`.
- Send data to Firestore.

CSV file:

<img width="1280" height="762" alt="telegram-cloud-photo-size-5-6073278881663227744-y" src="https://github.com/user-attachments/assets/be4621cc-7d17-4634-b520-2ca1b576f25e" />

Firestore:

<img width="1586" height="686" alt="Screenshot 2026-11-27 at 2 28 04 in the afternoon" src="https://github.com/user-attachments/assets/325b4374-54b7-48fa-82d5-50a7ea8db5a9" />

## Task 5 : Invalid UID → Long Beep
- Buzzer 3 s.
- Display `Unknown Card`.
- Do not save or send data.


## Demo Video
[Demo video](https://drive.google.com/file/d/1jDCQZULOAitNKbw6QzxJgRG4MsfzuhmB/view?usp=sharing)
