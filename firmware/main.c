/*
 * Juletre: an advent tree. 24 warm-white LEDs, charlieplexed on PA1..PA6 of an
 * ATtiny414, a 32.768 kHz crystal for the clock, one button.
 *
 * Calendar: on 1 December LED 1 is lit, on the 8th LEDs 1-8, and so on. The newest
 * one twinkles, the others glow. From 25 December all 24 glow and twinkle.
 * Lit 06:00-10:00 and 15:00-23:00, dark otherwise.
 *
 * Setting (battery in, or the button held for 2 s):
 *   1. Date: the lit LEDs count the day of December, starting at 24 after a new
 *      battery. Press to add one (24 wraps to 1). Leave it for 5 s.
 *   2. Hour: the lit LEDs blink and count the hour. Press to add one (24 = midnight).
 *      Leave it for 5 s: the clock starts at that hour, 00 minutes.
 * A short press otherwise turns the lights on or off until the next scheduled
 * change.
 *
 * Display: one LED at a time. TCA0 overflows 2400 times a second; each overflow
 * moves to the next LED, switches it on and sets CMP0 to switch it off after
 * level[i] ticks, so every LED gets a 1/24 slot at 100 Hz. At most one LED is ever
 * on. Clock: the RTC's periodic interrupt from the crystal, once a second, which
 * keeps running in power-down (DS40001912A table 11-2) at about 0.7 uA.
 *
 * CPU clock: OSC20M / 16 = 1.25 MHz (1 MHz if the fuse selects 16 MHz; only the
 * debounce delays care).
 */
#include <avr/interrupt.h>
#include <avr/io.h>
#include <avr/sleep.h>
#include <stdint.h>
#include <util/delay.h>

#include "leds.h"

/* Lit windows, in hours [from, to). */
static const uint8_t windows[][2] = {{6, 10}, {15, 23}};
#define N_WINDOWS (sizeof windows / sizeof windows[0])

/* Crystal correction in ppm, positive when the clock runs fast. With C2, C3 the
 * load is close to the crystal's 7 pF, so this should stay near 0 (the crystal is
 * +-20 ppm): measure over a few days at bring-up and set it if needed. */
#ifndef XTAL_PPM
#define XTAL_PPM 0
#endif

#define SLOT_TICKS 520                /* 1.25 MHz / 2400 slots per second */
#define MAX_ON (SLOT_TICKS - 40)      /* leave time for the overflow ISR */

/* Brightness, 0..255 before gamma. BASE is the steady glow and sets battery life,
 * SPARK the peak of a twinkle. Tune at bring-up. */
#define BASE 100                      /* about 15 % of a slot after gamma */
#define SPARK 255
#define NEW_CHANCE 10                 /* newest LED, per 20 ms step, of 256 */
#define ALL_CHANCE 6                  /* after the 24th, one random LED */
#define SET_LEVEL 140                 /* LEDs while setting */

/* Supply compensation. The LED drops about VF_CV centivolts, so its current is
 * roughly (VDD - VF) / R: a fresh 3.0 V cell gives about twice the current of a
 * tired 2.8 V one. On-times are scaled by (300 - VF) / (VDD - VF), capped at
 * COMP_MAX. VF_CV is a guess from the XL-1608WWC-06 curve (datasheet p. 6):
 * measure it at bring-up. */
#define VF_CV 262
#define COMP_MAX (3 * 256)

#define LINES_MASK (PIN1_bm | PIN2_bm | PIN3_bm | PIN4_bm | PIN5_bm | PIN6_bm)
#define LONG_PRESS 200                /* t10 units: 2 s */
#define SET_TIMEOUT 500               /* 5 s */

static volatile uint16_t level[N_LEDS];  /* on-time in TCA ticks */
static volatile uint8_t slot;
static volatile uint8_t frames;          /* 100 Hz while the display runs */
static volatile uint16_t t10;            /* 10 ms units, coarse (1 s) when dark */
static volatile uint8_t display_on;

/* Clock: day of December (0 = not set, 25 = after the 24th) and seconds of day. */
static volatile uint8_t day;
static volatile uint32_t sod;

static uint8_t glow[N_LEDS];
static uint16_t comp = 256;
static uint16_t rng = 0xACE1;
static int8_t override;                  /* +1 forced on, -1 forced off, 0 none */

static uint8_t rand8(void)
{
    rng ^= rng << 7;
    rng ^= rng >> 9;
    rng ^= rng << 8;
    return (uint8_t)rng;
}

static uint8_t button_down(void)
{
    return !(PORTB.IN & PIN1_bm);
}

/* ---------------------------------------------------------------- interrupts */

ISR(TCA0_OVF_vect)
{
    PORTA.DIRCLR = LINES_MASK;
    PORTA.OUTCLR = LINES_MASK;
    uint8_t i = slot + 1;
    if (i >= N_LEDS) {
        i = 0;
        frames++;
        t10++;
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
    static uint32_t corr;
    uint8_t step = 1;
#if XTAL_PPM != 0
    if (++corr >= 1000000UL / (XTAL_PPM > 0 ? XTAL_PPM : -XTAL_PPM)) {
        corr = 0;
        step = XTAL_PPM > 0 ? 0 : 2;    /* drop or add one second */
    }
#else
    (void)corr;
#endif
    sod += step;
    if (sod >= 86400UL) {
        sod -= 86400UL;
        if (day && day < 25)
            day++;
    }
    if (!display_on)
        t10 += 100;
    RTC.PITINTFLAGS = RTC_PI_bm;
}

ISR(PORTB_PORT_vect)
{
    PORTB.INTFLAGS = PIN1_bm;           /* only here to wake the CPU */
}

/* ---------------------------------------------------------------- hardware */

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
    PORTA.PIN7CTRL = PORT_PULLUPEN_bm;  /* unused */
    PORTB.PIN0CTRL = PORT_PULLUPEN_bm;  /* unused */
    /* PB2/PB3 carry the crystal: left alone. */
    /* Button on PB1 to GND. BOTHEDGES wakes from power-down on any pin
     * (DS40001912A, PORT, "will wake system" table). */
    PORTB.DIRCLR = PIN1_bm;
    PORTB.PIN1CTRL = PORT_PULLUPEN_bm | PORT_ISC_BOTHEDGES_gc;
}

static void clock_init(void)
{
    _PROTECTED_WRITE(CLKCTRL.MCLKCTRLB, CLKCTRL_PDIV_16X_gc | CLKCTRL_PEN_bm);
    _PROTECTED_WRITE(CLKCTRL.XOSC32KCTRLA, CLKCTRL_CSUT_64K_gc | CLKCTRL_ENABLE_bm);
    while (RTC.STATUS || RTC.PITSTATUS)
        ;
    RTC.CLKSEL = RTC_CLKSEL_TOSC32K_gc;
    RTC.PITINTCTRL = RTC_PI_bm;
    RTC.PITCTRLA = RTC_PERIOD_CYC32768_gc | RTC_PITEN_bm;   /* 1 s */
}

static void display_start(void)
{
    if (display_on)
        return;
    display_on = 1;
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
    for (uint8_t i = 0; i < N_LEDS; i++) {
        glow[i] = 0;
        level[i] = 0;
    }
    display_on = 0;
}

/* One 20 ms step with the display on (idle), or one sleep in power-down until
 * the next second or the button when it is off. */
static void pause(void)
{
    if (display_on) {
        uint8_t f0 = frames;
        set_sleep_mode(SLEEP_MODE_IDLE);
        while ((uint8_t)(frames - f0) < 2)
            sleep_mode();
    } else {
        set_sleep_mode(SLEEP_MODE_PWR_DOWN);
        sleep_mode();
    }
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

/* Rough perceptual curve: level^2, scaled to the slot, then compensated. */
static void show(void)
{
    for (uint8_t i = 0; i < N_LEDS; i++) {
        uint32_t t = (uint32_t)glow[i] * glow[i] * MAX_ON / (255UL * 255UL);
        t = t * comp >> 8;
        if (t > MAX_ON)
            t = MAX_ON;
        cli();
        level[i] = (uint16_t)t;
        sei();
    }
}

/* ---------------------------------------------------------------- behaviour */

static uint8_t scheduled_on(void)
{
    uint8_t h = (uint8_t)(sod / 3600UL);
    for (uint8_t w = 0; w < N_WINDOWS; w++)
        if (h >= windows[w][0] && h < windows[w][1])
            return 1;
    return 0;
}

/* One animation step: LEDs 1..n glow, the newest twinkles; after the 24th all
 * twinkle at random. */
static void animate(void)
{
    uint8_t d = day;
    uint8_t n = d > N_LEDS ? N_LEDS : d;
    for (uint8_t i = 0; i < N_LEDS; i++) {
        uint8_t target = i < n ? BASE : 0;
        uint8_t g = glow[i];
        if (g > target)
            g -= (g - target) / 12 + 1;
        else if (g < target)
            g++;
        glow[i] = g;
    }
    if (d <= N_LEDS) {
        if (n && rand8() < NEW_CHANCE)
            glow[n - 1] = SPARK;
    } else if (rand8() < ALL_CHANCE) {
        glow[rand8() % N_LEDS] = SPARK;
    }
    show();
}

/* Light LEDs 1..n at the setting level, blinking if asked. */
static void show_count(uint8_t n, uint8_t blink)
{
    uint8_t on = !blink || (frames & 0x20);
    for (uint8_t i = 0; i < N_LEDS; i++)
        glow[i] = (on && i < n) ? SET_LEVEL : 0;
    show();
}

/* Wait for a release, ignoring bounce. */
static void wait_release(void)
{
    _delay_ms(30);
    while (button_down())
        pause();
    _delay_ms(30);
}

/* Count presses from start (1..24, wrapping) until SET_TIMEOUT without one. */
static uint8_t ask_count(uint8_t n, uint8_t blink)
{
    uint16_t last = t10;
    while ((uint16_t)(t10 - last) < SET_TIMEOUT) {
        show_count(n, blink);
        pause();
        if (button_down()) {
            n = n % N_LEDS + 1;
            wait_release();
            last = t10;
        }
    }
    return n;
}

static void set_clock(void)
{
    update_comp();
    display_start();
    /* First time (battery in): start at 24, the day the tree is given. */
    uint8_t d = ask_count(day >= 1 && day <= N_LEDS ? day : N_LEDS, 0);
    uint8_t h0 = day ? (uint8_t)(sod / 3600UL) : 12;   /* first time: start at 12 */
    uint8_t h = ask_count(h0 ? h0 : 24, 1);
    cli();
    day = d;
    sod = (uint32_t)(h % 24) * 3600UL;
    sei();
    override = 0;
    for (uint8_t k = 0; k < 100; k++) {  /* 2 s of all LEDs twinkling: done */
        for (uint8_t i = 0; i < N_LEDS; i++)
            glow[i] = rand8() & 0x80 ? SPARK : 60;
        show();
        pause();
    }
    display_stop();
}

int main(void)
{
    clock_init();
    pins_init();
    sei();

    set_clock();                        /* battery just went in */

    uint8_t last_sched = scheduled_on();
    uint16_t minute = 0;
    for (;;) {
        uint8_t sched = scheduled_on();
        if (sched != last_sched) {
            override = 0;               /* a scheduled change ends any override */
            last_sched = sched;
        }
        uint8_t lit = override ? override > 0 : sched;
        if (lit && !display_on) {
            update_comp();
            display_start();
        } else if (!lit && display_on) {
            display_stop();
        }
        if (display_on) {
            animate();
            if (++minute >= 3000) {     /* once a minute */
                minute = 0;
                update_comp();
            }
        }
        pause();

        if (button_down()) {
            _delay_ms(30);
            uint16_t t0 = t10;
            while (button_down() && (uint16_t)(t10 - t0) < LONG_PRESS)
                pause();
            if (button_down()) {        /* held 2 s: set the clock */
                display_stop();
                wait_release();
                set_clock();
            } else {
                wait_release();
                override = lit ? -1 : 1;
            }
        }
    }
}
