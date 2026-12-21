/* SPDX-License-Identifier: AGPL-3.0-only AND MIT
 * Experimental, stateless-RAM clock differential refresh for the pinned 70-byte ABI.
 * Revision 4 extends paired erase phases; active draw phases stay as v0.1.8.
 * Historical v0.1.6 Waveshare reference and MIT permission remain in
 * upstream/waveshare-partial/; orchestration is AGPL-3.0-only.
 * No OTP writes, framebuffer, controller-RAM retention or new task is used.
 */
static uint8_t clock_partial_lut_byte(unsigned index) {
    const uint8_t *golden=(const uint8_t *)0x1459cu;
    /* Relative to v0.1.8, extend TP[0B] 3->6 and TP[2B] 12->15. The erase
     * row adds equal nominal VSH1/VSL code-duration units; the active draw
     * phases do not change. This is NOT proof of electrical charge balance.
     * Extra VSS dwell affects other rows and is not proven no-drive.
     * Unchanged BB/WW source rows remain masked to VSS.
     * v0.1.6 used a single short phase and showed red/ghosted strokes on device.
     * No source/gate/VCOM voltage or frame-rate register is changed here. */
    if(index==36u)return 6u;
    if(index==46u)return 15u;
    if(index>=35u)return golden[index];
    if(index>=7u && index<14u)return golden[index];
    if(index>=14u && index<21u)return golden[index-14u];
    return 0;
}
static unsigned clock_old_drive_pixel(uint32_t old_seconds,uint32_t new_seconds,unsigned x,unsigned y) {
    unsigned nx,ny;
    /* Synthetic OLD RAM: drive a one-pixel white halo around disappearing
     * strokes, never around added-only strokes or over target black pixels.
     * This tests edge coverage; it is not a validated optical correction. */
    if(x<57u || x>=159u || y<30u || y>=75u)return 0;
    if(clock_time_pixel(old_seconds,x,y))return 1;
    if(clock_time_pixel(new_seconds,x,y))return 0;
    for(nx=x-1u;nx<=x+1u;nx++)
        for(ny=y-1u;ny<=y+1u;ny++)
            if(clock_time_pixel(old_seconds,nx,ny) && !clock_time_pixel(new_seconds,nx,ny))return 1;
    return 0;
}
static void clock_command(uint8_t command,uint8_t data) {
    GOLD_EPD_COMMAND(command);GOLD_EPD_BYTE(data);
}
static int clock_wait_idle(void) {
    unsigned count;
    for(count=0;count<1000u;count++) {
        if(!GOLD_PIN_READ(9))return 1;
        ink_epd_delay(10);
    }
    return !GOLD_PIN_READ(9);
}
static void clock_fault(InkState *s) {
    /* No SPI commands after a timeout. Cut the original panel power and hold
     * reset low. Latch until MCU reset; automatic full refresh must not retry. */
    GOLD_GPIO_WRITE(20,1);GOLD_GPIO_WRITE(10,0);
    GOLD_EPD_INITIALIZED=0;s->clock_partial_enabled=0;
    s->clock_partial_flags=CLOCK_FAULT;s->clock_partial_count=0;
    ink_refresh_led(0,1);
}
static int clock_partial_init(void) {
    unsigned i;const uint8_t *voltages=(const uint8_t *)0x145e2u;
    /* Same power/reset, dimensions, data direction, VCOM and analog/gate/source
     * values as the pinned golden BW path. Replace only the LUT and border. */
    GOLD_GPIO_WRITE(20,0);ink_refresh_led(0,0);ink_epd_delay(100);
    GOLD_GPIO_WRITE(10,1);ink_epd_delay(200);
    GOLD_GPIO_WRITE(10,0);ink_epd_delay(2);
    GOLD_GPIO_WRITE(10,1);ink_epd_delay(200);
    if(!clock_wait_idle())return 0;
    GOLD_EPD_COMMAND(0x12);ink_epd_delay(10);if(!clock_wait_idle())return 0;
    clock_command(0x74,0x54);clock_command(0x7e,0x3b);
    clock_command(0x01,211);GOLD_EPD_BYTE(0);GOLD_EPD_BYTE(0);
    clock_command(0x11,1);clock_command(0x44,0);GOLD_EPD_BYTE(12);
    clock_command(0x45,211);GOLD_EPD_BYTE(0);GOLD_EPD_BYTE(0);GOLD_EPD_BYTE(0);
    clock_command(0x3c,0); /* border follows the masked LUT0; no-drive is not proven */
    clock_command(0x2c,0x5a);clock_command(0x03,voltages[0]);
    GOLD_EPD_COMMAND(0x04);for(i=1;i<4u;i++)GOLD_EPD_BYTE(voltages[i]);
    clock_command(0x3a,voltages[4]);clock_command(0x3b,voltages[5]);
    GOLD_EPD_COMMAND(0x32);for(i=0;i<70u;i++)GOLD_EPD_BYTE(clock_partial_lut_byte(i));
    ink_epd_delay(100);GOLD_EPD_INITIALIZED=1;return 1;
}
static int clock_partial_eligible(InkState *s,uint32_t minute) {
    Telemetry sample;
    if(!s->clock_partial_enabled || !(s->clock_partial_flags&CLOCK_BASELINE) ||
       (s->clock_partial_flags&CLOCK_FAULT) ||
       (s->clock_partial_limit && s->clock_partial_count>=s->clock_partial_limit) || s->mode!=2u ||
       s->transform!=11u || s->scale || s->color!=2u ||
       minute!=s->last_render_key+1u || minute/1440u!=s->last_render_key/1440u)return 0;
    sample_telemetry(&sample);
    /* Conservative experiment gate; die temperature is NOT panel temperature. */
    return sample.flags==12u && sample.millivolts>=2500u &&
           sample.temperature>=15 && sample.temperature<=35;
}
static void render_clock_partial(InkState *s,uint32_t minute) {
    uint32_t old_seconds=s->last_render_key*60u,new_seconds=minute*60u;
    unsigned plane,row,column,bit;uint8_t packed;
    s->clock_partial_flags=0;
    if(!clock_partial_init()) {clock_fault(s);return;}
    for(plane=0;plane<2u;plane++) {
        /* 0x24 is target B/W. 0x26 is a synthetic OLD reference with
         * a one-pixel erase halo, never red RAM in this custom LUT.
         * Re-seed ALL RAM after EVERY power cycle. Outside the time plus
         * halo extent both planes are 1; LUT3 zero is not proven no-drive. */
        if(plane)GOLD_EPD_RED();else GOLD_EPD_BLACK();
        for(row=0;row<212u;row++) {
            for(column=0;column<13u;column++) {
                packed=255;
                for(bit=0;bit<8u;bit++)
                    if(plane?clock_old_drive_pixel(old_seconds,new_seconds,row,column*8u+bit):
                             clock_time_pixel(new_seconds,row,column*8u+bit))packed^=(uint8_t)(128u>>bit);
                GOLD_EPD_BYTE(packed);
            }
            if((row&7u)==7u)ink_epd_delay(1);
        }
    }
    if(!clock_wait_idle()) {clock_fault(s);return;}
    /* Known golden activation, not an unverified ping-pong/0x37 mode. */
    clock_command(0x22,0xc7);GOLD_EPD_COMMAND(0x20);ink_epd_delay(10);
    if(!clock_wait_idle()) {clock_fault(s);return;}
    ink_epd_delay(200);
    clock_command(0x22,0xc3);GOLD_EPD_COMMAND(0x20);ink_epd_delay(10);
    if(!clock_wait_idle()) {clock_fault(s);return;}
    clock_command(0x10,1);ink_epd_delay(100);
    GOLD_GPIO_WRITE(20,1);ink_refresh_led(0,1);ink_epd_delay(100);
    GOLD_EPD_INITIALIZED=0;s->last_render_key=minute;
    if(s->clock_partial_count<255u)s->clock_partial_count++;
    s->clock_partial_flags=CLOCK_BASELINE|CLOCK_LAST_PARTIAL;
}
static uint32_t native_sync_wait(InkState *s) {
    uint32_t elapsed=(uint32_t)(RTC_SECONDS-s->rtc_at_sync);
    /* Original WebUI sends SET_TIME followed by SET_DISPLAY_MODE. Give the
     * following mode command time to arrive before auto-rendering the old page. */
    return (s->clock_partial_flags&CLOCK_SYNC_PENDING) && elapsed<2u?(2u-elapsed)*100000u:0u;
}
static void render_native_tick(InkState *s) {
    uint32_t seconds;Telemetry sample;
    if((s->clock_partial_flags&CLOCK_FAULT) || native_sync_wait(s))return;
    sample_telemetry(&sample);
    if((sample.flags&4u) && sample.millivolts<2500u) {
        s->clock_partial_flags|=CLOCK_DEFERRED_LOW_VOLTAGE;return;
    }
    s->clock_partial_flags&=(uint8_t)~CLOCK_DEFERRED_LOW_VOLTAGE;
    if(page_local_seconds(s,&seconds) && clock_partial_eligible(s,seconds/60u))
        render_clock_partial(s,seconds/60u);
    else render_page(s);
}
static uint32_t native_wait_ticks(InkState *s) {
    uint32_t seconds,period,delay,tick=GOLD_TICK_US;
    if((s->mode!=1u && s->mode!=2u) || (s->clock_partial_flags&CLOCK_FAULT) ||
       !page_local_seconds(s,&seconds))return 0xffffffffu;
    delay=native_sync_wait(s);if(delay)return delay;
    if(native_render_key(s)!=s->last_render_key &&
       !(s->clock_partial_flags&CLOCK_DEFERRED_LOW_VOLTAGE))return 1u;
    period=s->mode==1u?3600u:60u;
    return ((period-seconds%period)*1000000u+tick-1u)/tick;
}
