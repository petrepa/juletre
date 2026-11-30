/*
 * Juletre: 24 warm-white LEDs, charlieplexed on PA1..PA6 of an ATtiny414.
 *
 * Display: one LED at a time. TCA0 overflows 2400 times a second; each overflow
 * moves to the next LED, switches it on and sets CMP0 to switch it off after
 * level[i] ticks. So every LED gets a 1/24 slot at 100 Hz, and its brightness is
 * the part of that slot it is on. At most one LED is ever on: the battery sees
 * the current of one LED times the average level, never more.
 *
 * Animation: every LED glows at a low base level, and now and then one sparkles
 * up and fades back, like tree lights.
 *
 * Power: the button toggles on/off. When switched on it runs ON_HOURS, sleeps
 * OFF_HOURS, and repeats, like shop-bought ornaments with a 6 h timer. Off is
 * power-down with only the RTC running (datasheet DS40001912A table 34-5: about
 * 0.7 uA). The day drifts with the internal 32 kHz oscillator; pressing the
 * button twice at the wanted time restarts the cycle.
 *
 * Clock: OSC20M / 16 = 1.25 MHz (or 1 MHz if the fuse selects 16 MHz).
 */
#include <avr/interrupt.h>
#include <avr/io.h>
#include <avr/sleep.h>
#include <stdint.h>
#include <util/delay.h>

#include "leds.h"

#define ON_HOURS 6
#define OFF_HOURS 18
#define PIT_SECONDS 8                 /* RTC PIT period, see rtc_init */
#define TICKS_PER_HOUR (3600 / PIT_SECONDS)

#define SLOT_TICKS 520                /* 1.25 MHz / 2400 slots per second */
#define MAX_ON (SLOT_TICKS - 40)      /* leave time for the overflow ISR */

/* Brightness, 0..255 before gamma. BASE sets the steady glow and so the battery
 * life; SPARK is the peak of a twinkle. Tune at bring-up. */
#define BASE 100                      /* about 15 % of a slot after gamma */
#define SPARK 255
#define SPARK_CHANCE 6                /* per 20 ms step, out of 256 */

/* Supply compensation. The LED drops about VF_CV centivolts, so its current is
 * roughly (VDD - VF) / R: a fresh 3.0 V cell gives about twice the current of a
 * tired 2.8 V one. On-times are scaled by (300 - VF) / (VDD - VF), capped at
 * COMP_MAX. VF_CV is a guess from the XL-1608WWC-06 curve (datasheet p. 6):
 * measure it at bring-up. */
#define VF_CV 262
#define COMP_MAX (3 * 256)

#define LINES_MASK (PIN1_bm | PIN2_bm | PIN3_bm | PIN4_bm | PIN5_bm | PIN6_bm)

static volatile uint16_t level[N_LEDS];  /* on-time in TCA ticks */
static volatile uint8_t slot;
static volatile uint8_t frames;          /* counts 100 Hz frames */
static volatile uint16_t hours_ticks;    /* PIT ticks in the current phase */
static volatile uint8_t button_event;

static uint8_t glow[N_LEDS];             /* animation level 0..255 */
static uint16_t comp = 256;              /* supply compensation, Q8 */
static uint16_t rng = 0xACE1;

static uint8_t rand8(void)
{
    rng ^= rng << 7;
    rng ^= rng >> 9;
    rng ^= rng << 8;
    return (uint8_t)rng;
}

/* Rough perceptual curve: level^2, scaled to the slot. */
static uint16_t to_ticks(uint8_t v)
{
    uint32_t t = (uint32_t)v * v * MAX_ON / (255UL * 255UL);
    return (uint16_t)t;
}

ISR(TCA0_OVF_vect)
{
    PORTA.DIRCLR = LINES_MASK;
    PORTA.OUTCLR = LINES_MASK;
    uint8_t i = slot + 1;
    if (i >= N_LEDS) {
        i = 0;
        frames++;
    }
    slot = i;
    uint16_t t = level[i];
    if (t) {
        uint8_t a = 1 << led_map[i][0];
        uint8_t c = 1 << led_map[i][1];
        PORTA.OUTSET = a;               /* cathode stays low */
        PORTA.DIRSET = a | c;
        TCA0.SINGLE.CMP0 = t;
        TCA0.SINGLE.INTFLAGS = TCA_SINGLE_CMP0_bm;
        TCA0.SINGLE.INTCTRL = TCA_SINGLE_OVF_bm | TCA_SINGLE_CMP0_bm;
        if (TCA0.SINGLE.CNT >= t) {     /* too short: the match is already past */
            PORTA.DIRCLR = LINES_MASK;
            TCA0.SINGLE.INTCTRL = TCA_SINGLE_OVF_bm;
        }
    } else {
        TCA0.SINGLE.INTCTRL = TCA_SINGLE_OVF_bm;
    }
    TCA0.SINGLE.INTFLAGS = TCA_SINGLE_OVF_bm;
}

ISR(TCA0_CMP0_vect)
{
    PORTA.DIRCLR = LINES_MASK;
    PORTA.OUTCLR = LINES_MASK;
    TCA0.SINGLE.INTFLAGS = TCA_SINGLE_CMP0_bm;
}

ISR(RTC_PIT_vect)
{
    hours_ticks++;
    RTC.PITINTFLAGS = RTC_PI_bm;
}

ISR(PORTB_PORT_vect)
{
    if (!(PORTB.IN & PIN1_bm))
        button_event = 1;               /* pressed: line pulled to GND */
    PORTB.INTFLAGS = PIN1_bm;
}

static void display_start(void)
{
    TCA0.SINGLE.PER = SLOT_TICKS - 1;
    TCA0.SINGLE.CNT = 0;
    TCA0.SINGLE.INTCTRL = TCA_SINGLE_OVF_bm;
    TCA0.SINGLE.CTRLA = TCA_SINGLE_CLKSEL_DIV1_gc | TCA_SINGLE_ENABLE_bm;
}

static void display_stop(void)
{
    TCA0.SINGLE.CTRLA = 0;
    TCA0.SINGLE.INTCTRL = 0;
    PORTA.DIRCLR = LINES_MASK;
    PORTA.OUTCLR = LINES_MASK;
}

static void rtc_init(void)
{
    while (RTC.STATUS || RTC.PITSTATUS)
        ;
    RTC.CLKSEL = RTC_CLKSEL_INT1K_gc;   /* 1.024 kHz from OSCULP32K */
    RTC.PITINTCTRL = RTC_PI_bm;
    RTC.PITCTRLA = RTC_PERIOD_CYC8192_gc | RTC_PITEN_bm;   /* 8 s */
}

static void pins_init(void)
{
    /* LED lines: inputs with the digital buffer off while not driven. */
    PORTA.DIRCLR = LINES_MASK;
    PORTA.OUTCLR = LINES_MASK;
    PORTA.PIN1CTRL = PORT_ISC_INPUT_DISABLE_gc;
    PORTA.PIN2CTRL = PORT_ISC_INPUT_DISABLE_gc;
    PORTA.PIN3CTRL = PORT_ISC_INPUT_DISABLE_gc;
    PORTA.PIN4CTRL = PORT_ISC_INPUT_DISABLE_gc;
    PORTA.PIN5CTRL = PORT_ISC_INPUT_DISABLE_gc;
    PORTA.PIN6CTRL = PORT_ISC_INPUT_DISABLE_gc;
    /* Unused pins: pull-ups, so they do not float. */
    PORTA.PIN7CTRL = PORT_PULLUPEN_bm;
    PORTB.PIN0CTRL = PORT_PULLUPEN_bm;
    PORTB.PIN2CTRL = PORT_PULLUPEN_bm;
    PORTB.PIN3CTRL = PORT_PULLUPEN_bm;
    /* Button on PB1 to GND. BOTHEDGES wakes from power-down on any pin
     * (DS40001912A, PORT, "will wake system" table). */
    PORTB.DIRCLR = PIN1_bm;
    PORTB.PIN1CTRL = PORT_PULLUPEN_bm | PORT_ISC_BOTHEDGES_gc;
}

/* Wait about n frames (10 ms each) while the display runs. */
static void wait_frames(uint8_t n)
{
    uint8_t f0 = frames;
    set_sleep_mode(SLEEP_MODE_IDLE);
    while ((uint8_t)(frames - f0) < n)
        sleep_mode();
}

/* Sleep in power-down until the button, or the timer if ticks is not 0. */
static uint8_t sleep_until(uint16_t ticks)
{
    display_stop();
    set_sleep_mode(SLEEP_MODE_PWR_DOWN);
    while (!button_event && (ticks == 0 || hours_ticks < ticks))
        sleep_mode();
    return button_event;
}

/* VDD in centivolts: measure the 1.1 V reference against VDD. */
static uint16_t vdd_cv(void)
{
    VREF.CTRLA = VREF_ADC0REFSEL_1V1_gc;
    ADC0.CTRLC = ADC_PRESC_DIV4_gc | ADC_REFSEL_VDDREF_gc | ADC_SAMPCAP_bm;
    ADC0.MUXPOS = ADC_MUXPOS_INTREF_gc;
    ADC0.CTRLA = ADC_ENABLE_bm;
    uint16_t r = 0;
    for (uint8_t k = 0; k < 2; k++) {   /* first result is thrown away */
        ADC0.COMMAND = ADC_STCONV_bm;
        while (!(ADC0.INTFLAGS & ADC_RESRDY_bm))
            ;
        r = ADC0.RES;
    }
    ADC0.CTRLA = 0;
    return r ? (uint16_t)(112640UL / r) : 0;   /* 110 cV * 1024 / r */
}

static void update_comp(void)
{
    uint16_t v = vdd_cv();
    if (v <= VF_CV + (300 - VF_CV) * 256UL / COMP_MAX)
        comp = COMP_MAX;
    else
        comp = (uint16_t)((300 - VF_CV) * 256UL / (v - VF_CV));
    if (comp > COMP_MAX)
        comp = COMP_MAX;
}

static void animate(void)
{
    for (uint8_t i = 0; i < N_LEDS; i++) {
        uint8_t g = glow[i];
        if (g > BASE)
            g -= (g - BASE) / 12 + 1;   /* sparkle fades back to the glow */
        else if (g < BASE)
            g++;                        /* fade in after power-on */
        glow[i] = g;
    }
    if (rand8() < SPARK_CHANCE)
        glow[rand8() % N_LEDS] = SPARK;
    for (uint8_t i = 0; i < N_LEDS; i++) {
        uint32_t t = (uint32_t)to_ticks(glow[i]) * comp >> 8;
        if (t > MAX_ON)
            t = MAX_ON;
        cli();
        level[i] = (uint16_t)t;
        sei();
    }
}

/* Run the lights until the button or the end of the on-phase. */
static uint8_t run_lights(uint16_t ticks)
{
    uint16_t n = 0;
    update_comp();
    display_start();
    while (!button_event && hours_ticks < ticks) {
        animate();
        wait_frames(2);
        if (++n == 3000) {              /* once a minute */
            n = 0;
            update_comp();
        }
    }
    display_stop();
    for (uint8_t i = 0; i < N_LEDS; i++) {
        glow[i] = 0;
        level[i] = 0;
    }
    return button_event;
}

static void debounce(void)
{
    /* Wait out the bounce, then for the release (power-down, woken by the
     * release edge), then the release bounce. */
    display_stop();
    _delay_ms(30);
    set_sleep_mode(SLEEP_MODE_PWR_DOWN);
    while (!(PORTB.IN & PIN1_bm))
        sleep_mode();
    _delay_ms(30);
    button_event = 0;
}

int main(void)
{
    _PROTECTED_WRITE(CLKCTRL.MCLKCTRLB, CLKCTRL_PDIV_16X_gc | CLKCTRL_PEN_bm);
    pins_init();
    rtc_init();
    sei();

    /* Battery in: a few seconds of light to show it works, then off. */
    hours_ticks = 0;
    run_lights(1);
    for (;;) {
        button_event = 0;
        sleep_until(0);                 /* off until pressed */
        debounce();
        /* On: ON_HOURS lit, OFF_HOURS dark, repeated, until the button. */
        for (;;) {
            hours_ticks = 0;
            if (run_lights((uint16_t)ON_HOURS * TICKS_PER_HOUR))
                break;
            hours_ticks = 0;
            if (sleep_until((uint16_t)OFF_HOURS * TICKS_PER_HOUR))
                break;
        }
        debounce();
    }
}
