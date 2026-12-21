/* SPDX-License-Identifier: AGPL-3.0-only
 * CC26x0r2 BATMON. VDDS supply voltage and calibrated die temperature.
 * Reference: TI SDK 5.30 aon_batmon.c/.h, retained under upstream/ti-batmon/.
 * No ADC pins, regulator changes, battery chemistry or capacity assumptions.
 */
typedef struct {uint16_t millivolts;int16_t temperature;uint8_t flags,bars;} Telemetry;
#define BATMON_WORD(offset) (*(volatile uint32_t *)(0x40095000u+(offset)))
static uint32_t battery_raw(void) {
    uint32_t control=BATMON_WORD(0);
    if((control&3u)!=3u) {BATMON_WORD(0)=control|3u;return 0;}
    return BATMON_WORD(0x28);
}
uint32_t ink_battery_millivolts(void) {
    uint32_t raw=battery_raw(),millivolts;
    if(raw&~0x7ffu)return 0;
    millivolts=(raw*1000u+128u)/256u;
    return millivolts>=1800u && millivolts<=3800u?millivolts:0u;
}
static uint8_t voltage_bars(uint32_t millivolts) {
    /* Supply-voltage bands, NOT a state-of-charge percentage. */
    if(!millivolts)return 0;
    return millivolts>=3000u?4u:millivolts>=2800u?3u:millivolts>=2500u?2u:millivolts>=2200u?1u:0u;
}
static void sample_telemetry(Telemetry *sample) {
    uint32_t raw=battery_raw(),temp=BATMON_WORD(0x30),mv;
    int32_t fixed,slope,correction,celsius;
    zero_bytes(sample,sizeof(*sample));
    if(raw&~0x7ffu)return;
    mv=(raw*1000u+128u)/256u;
    if(mv<1800u || mv>3800u)return;
    sample->millivolts=(uint16_t)mv;sample->flags=4;sample->bars=voltage_bars(mv);
    if(temp&~0x1ffffu)return;
    fixed=(int32_t)(temp&0x1ffffu);if(fixed&0x10000)fixed-=0x20000;
    slope=(int8_t)*(volatile const uint8_t *)0x5000130cu;
    correction=(slope*((int32_t)raw-768))>>4;
    celsius=(fixed-correction+128)>>8;
    if(celsius < -40 || celsius > 85)return;
    sample->temperature=(int16_t)celsius;sample->flags|=8u;
}
