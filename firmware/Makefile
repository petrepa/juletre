# ATtiny414 firmware. Needs avr-gcc and avr-libc 2.1 or newer (tinyAVR 1-series).
# Flash over UPDI with a USB-serial adapter (serialUPDI):
#   make flash PORT=/dev/ttyUSB0
MCU   = attiny414
F_CPU = 1250000UL
CFLAGS = -mmcu=$(MCU) -DF_CPU=$(F_CPU) -Os -Wall -Wextra -std=c11 -flto

all: juletre.hex
	@avr-size juletre.elf

juletre.elf: main.c leds.h
	avr-gcc $(CFLAGS) -o $@ main.c

juletre.hex: juletre.elf
	avr-objcopy -O ihex -R .eeprom $< $@

flash: juletre.hex
	avrdude -c serialupdi -p t414 -P $(PORT) -b 115200 -U flash:w:juletre.hex:i

clean:
	rm -f juletre.elf juletre.hex
