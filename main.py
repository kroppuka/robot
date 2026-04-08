# main.py
# Полная интеграция: BLE управление, RFID, светодиод, движение, захват

import time
import bluetooth
from machine import Pin, PWM, I2C
import neopixel

from MX1508 import MX1508
from BLEUART import BLEUART
from ntag_reader import NTAGReader
# from TCS34725 import TCS34725

import config

# ====================== Инициализация компонентов ======================
# --- Двигатели ---
motor_left = MX1508(config.LEFT_MOTOR_IN1, config.LEFT_MOTOR_IN2)
motor_right = MX1508(config.RIGHT_MOTOR_IN1, config.RIGHT_MOTOR_IN2)

def set_motors(left_speed, right_speed):
    if left_speed > 0:
        motor_left.forward(left_speed)
    elif left_speed < 0:
        motor_left.reverse(-left_speed)
    else:
        motor_left.stop()

    if right_speed > 0:
        motor_right.forward(right_speed)
    elif right_speed < 0:
        motor_right.reverse(-right_speed)
    else:
        motor_right.stop()

# --- Сервопривод ---
servo_pwm = PWM(Pin(config.SERVO_PWM_PIN), freq=50)
SERVO_STOP = 70
SERVO_FWD = 20
SERVO_REV = 120

def set_servo(speed):
    if speed > 0:
        duty = int(SERVO_STOP - (SERVO_STOP - SERVO_FWD) * speed / 100)
    elif speed < 0:
        duty = int(SERVO_STOP + (SERVO_REV - SERVO_STOP) * (-speed) / 100)
    else:
        duty = SERVO_STOP
    servo_pwm.duty(duty)

# --- Светодиод ---
led = neopixel.NeoPixel(Pin(config.LED_PIN), config.LED_COUNT)
def set_led_color(r, g, b):
    for i in range(config.LED_COUNT):
        led[i] = (r, g, b)
    led.write()

# --- RFID ---
rfid_reader = NTAGReader(sck=config.RFID_SCK, mosi=config.RFID_MOSI,
                         miso=config.RFID_MISO, cs=config.RFID_CS, rst=config.RFID_RST)
rfid_reader.led = Pin(2, Pin.OUT)
rfid_reader.led.value(0)

# --- BLE UART ---
ble = bluetooth.BLE()
uart = BLEUART(ble, name="MCP_Robot")
print("BLE активен, имя устройства: MCP_Robot")

# ====================== Глобальные переменные ======================
last_uid = None
servo_speed = 0

# ====================== Обработка BLE команд ======================
def handle_command(cmd_str):
    global servo_speed
    cmd_str = cmd_str.strip()
    if not cmd_str:
        return

    if cmd_str == '516':
        set_motors(800, 800)
    elif cmd_str == '615':
        set_motors(-800, -800)
    elif cmd_str == '507' or cmd_str == '606':
        set_motors(0, 0)
    elif cmd_str == '813':
        servo_speed = min(100, servo_speed + 20)
        set_servo(servo_speed)
    elif cmd_str == '714':
        servo_speed = max(-100, servo_speed - 20)
        set_servo(servo_speed)
    elif cmd_str == 'SERVO_STOP':
        servo_speed = 0
        set_servo(0)
    elif cmd_str == 'L':
        set_motors(-600, 600)
    elif cmd_str == 'R':
        set_motors(600, -600)
    elif cmd_str == 'SCAN':
        scan_and_report()
    else:
        print("Неизвестная команда:", cmd_str)

def scan_and_report():
    print("Сканирование RFID...")
    success, uid, data = rfid_reader.read_with_authentication()
    if success and uid:
        uid_str = rfid_reader.rfid.format_uid(uid)
        msg = f"UID:{uid_str}"
        if data and 'raw_text' in data and data['raw_text']:
            msg += f" DATA:{data['raw_text']}"
        uart.write(msg.encode())
        set_led_color(0, 255, 0)
        time.sleep(0.5)
        set_led_color(0, 0, 0)
    else:
        uart.write(b"RFID_ERROR")
        set_led_color(255, 0, 0)
        time.sleep(0.5)
        set_led_color(0, 0, 0)

def check_rfid_auto():
    global last_uid
    uid = rfid_reader.rfid.read_uid()
    if uid:
        uid_str = rfid_reader.rfid.format_uid(uid)
        if uid_str != last_uid:
            last_uid = uid_str
            print(f"Новая метка: {uid_str}")
            success, full_uid, data = rfid_reader.read_with_authentication()
            if success and full_uid:
                resource = "unknown"
                if data and 'raw_text' in data:
                    text = data['raw_text'].upper()
                    if "GOLD" in text:
                        resource = "GOLD"
                        set_led_color(255, 215, 0)
                    elif "SILVER" in text:
                        resource = "SILVER"
                        set_led_color(192, 192, 192)
                    else:
                        set_led_color(0, 255, 0)
                else:
                    set_led_color(0, 0, 255)
                uart.write(f"RESOURCE:{resource} UID:{uid_str}\n".encode())
            else:
                set_led_color(255, 0, 0)
                time.sleep(0.3)
                set_led_color(0, 0, 0)
    else:
        if last_uid is not None:
            last_uid = None
            set_led_color(0, 0, 0)

# ====================== Главный цикл ======================
print("Робот готов. Ожидание команд...")
set_led_color(0, 0, 255)
time.sleep(1)
set_led_color(0, 0, 0)

last_check = time.ticks_ms()
while True:
    if uart.any():
        raw = uart.read()
        if raw:
            try:
                cmd = raw.decode().strip()
                handle_command(cmd)
            except:
                pass

    now = time.ticks_ms()
    if time.ticks_diff(now, last_check) > 1000:
        check_rfid_auto()
        last_check = now

    time.sleep_ms(50)
