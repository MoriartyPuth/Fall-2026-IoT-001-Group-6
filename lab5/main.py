# Lab 5: Smart RFID System with Cloud & SD Logging
# ESP32 + MicroPython | RC522 + SD card + Firestore + Buzzer
# Required files on the ESP32: config.py, main.py, lib/mfrc522.py, lib/sdcard.py

from machine import Pin, SPI, SoftSPI
from mfrc522 import MFRC522
import sdcard
import os
import network
import urequests
import ntptime
import time

import config

# ---------------- CONFIG ----------------
SSID = config.SSID
PASSWORD = config.PASSWORD
PROJECT_ID = config.PROJECT_ID
FIRESTORE_URL = ("https://firestore.googleapis.com/v1/projects/{}/databases/"
                 "(default)/documents/rfid_logs").format(PROJECT_ID)

TZ_OFFSET = 7 * 3600          # Cambodia = UTC+7
ENABLE_WIFI = True           # set False to test the reader without WiFi/NTP
ENABLE_SD = True             # set False to test the reader without the SD card
CSV_PATH = "/sd/attendance.csv"
CSV_HEADER = "UID,Name,StudentID,Major,DateTime\n"

# Student database: UID (as printed by the classroom scan code) -> info
# Replace the UIDs below with your own cards' UIDs.
STUDENTS = {
    "10717516011523": {"name": "Your Name", "id": "S001", "major": "Your Major"},
    "2345678901": {"name": "Student Two",   "id": "S002", "major": "Computer Science"},
    "3456789012": {"name": "Student Three", "id": "S003", "major": "Electronics"},
}

# ---------------- HARDWARE ----------------
# Keep every SPI object GLOBAL so MicroPython never garbage-collects it.
spi_sd = None
cs_sd = None
spi_rfid = None
rdr = None


def init_rfid():
    """Same setup as the working classroom scan code (SPI 1)."""
    global spi_rfid, rdr
    spi_rfid = SPI(1, baudrate=1000000, polarity=0, phase=0,
                   sck=Pin(18), mosi=Pin(23), miso=Pin(19))
    rdr = MFRC522(spi=spi_rfid, gpioRst=Pin(22), gpioCs=Pin(16))


buzzer = Pin(4, Pin.OUT)
buzzer.value(0)


def beep(seconds):
    buzzer.value(1)
    time.sleep(seconds)
    buzzer.value(0)


# ---------------- WIFI + TIME ----------------
wlan = network.WLAN(network.STA_IF)


def connect_wifi(timeout=15):
    if not ENABLE_WIFI:
        return False
    wlan.active(True)
    if wlan.isconnected():
        return True
    wlan.connect(SSID, PASSWORD)
    print("Connecting WiFi", end="")
    t = 0
    while not wlan.isconnected() and t < timeout * 2:
        print(".", end="")
        time.sleep(0.5)
        t += 1
    print()
    if wlan.isconnected():
        print("Connected:", wlan.ifconfig())
        return True
    print("WiFi failed")
    return False


def sync_time():
    for _ in range(5):
        try:
            ntptime.settime()          # sets RTC to UTC
            print("Time synced")
            return True
        except Exception as e:
            print("NTP error:", e)
            time.sleep(1)
    return False


def get_datetime():
    """Return 'YYYY-MM-DD HH:MM:SS' in local time."""
    t = time.localtime(time.time() + TZ_OFFSET)
    return "{:04d}-{:02d}-{:02d} {:02d}:{:02d}:{:02d}".format(
        t[0], t[1], t[2], t[3], t[4], t[5])


# ---------------- SD CARD ----------------
def mount_sd():
    global spi_sd, cs_sd
    spi_sd = SoftSPI(baudrate=1000000, polarity=0, phase=0,
                     sck=Pin(14), mosi=Pin(15), miso=Pin(2))
    cs_sd = Pin(13)
    sd = sdcard.SDCard(spi_sd, cs_sd)
    os.mount(os.VfsFat(sd), "/sd")
    print("SD mounted")
    try:
        os.stat(CSV_PATH)
    except OSError:                    # file doesn't exist -> write header
        with open(CSV_PATH, "w") as f:
            f.write(CSV_HEADER)


def save_to_sd(uid, name, sid, major, dt):
    try:
        with open(CSV_PATH, "a") as f:
            f.write("{},{},{},{},{}\n".format(uid, name, sid, major, dt))
        print("Saved to SD")
        return True
    except Exception as e:
        print("SD error:", e)
        return False


# ---------------- FIRESTORE ----------------
def send_to_firestore(uid, name, sid, major, dt):
    if not connect_wifi():
        print("No WiFi - skipped Firestore")
        return False
    data = {"fields": {
        "uid":        {"stringValue": uid},
        "name":       {"stringValue": name},
        "student_id": {"stringValue": sid},
        "major":      {"stringValue": major},
        "datetime":   {"stringValue": dt},
    }}
    try:
        res = urequests.post(FIRESTORE_URL, json=data)
        print("Firestore status:", res.status_code)
        res.close()
        return True
    except Exception as e:
        print("Firestore error:", e)
        return False


# ---------------- MAIN ----------------
def main():
    if connect_wifi():
        sync_time()
    if ENABLE_SD:
        try:
            mount_sd()
        except Exception as e:
            print("SD mount failed:", e)

    init_rfid()                        # RFID is initialised LAST
    print("Scan RFID...")
    last_dbg = time.ticks_ms()
    while True:
        (stat, tag_type) = rdr.request(rdr.REQIDL)
        if time.ticks_diff(time.ticks_ms(), last_dbg) > 3000:
            print("no card yet (status 2 = idle, normal)")
            last_dbg = time.ticks_ms()
        if stat == rdr.OK:
            print("Card detected, reading UID...")
            (stat, raw_uid) = rdr.anticoll()
            if stat != rdr.OK:
                print("UID read failed, keep card steady")
            if stat == rdr.OK:
                uid = "".join([str(i) for i in raw_uid])
                print("UID:", uid)

                student = STUDENTS.get(uid)
                if student:                         # valid card
                    dt = get_datetime()
                    print("Welcome", student["name"], "|", dt)
                    beep(0.3)
                    save_to_sd(uid, student["name"], student["id"],
                               student["major"], dt)
                    send_to_firestore(uid, student["name"], student["id"],
                                      student["major"], dt)
                else:                               # unknown card
                    print("Unknown Card")
                    beep(3)
                time.sleep(1)                       # avoid double reads


main()
