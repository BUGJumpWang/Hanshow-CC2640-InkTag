/* SPDX-License-Identifier: AGPL-3.0-only
 * Stellar-M3N@ E31A common-anode RGB, corrected by physical color tests:
 * red DIO1, green DIO14, blue DIO0; logical masks remain R=1/G=2/B=4.
 * FM11NC08S SPI/IRQ wiring is supplied by the board owner.
 */
static void make_device_name(uint8_t *name) {
    static const char hex[] = "0123456789ABCDEF";
    const volatile uint8_t *address = FACTORY_BLE_ADDRESS;
    copy_bytes(name,(const uint8_t *)device_name,7);
    name[7]=(uint8_t)hex[address[1]>>4];name[8]=(uint8_t)hex[address[1]&15u];
    name[9]=(uint8_t)hex[address[0]>>4];name[10]=(uint8_t)hex[address[0]&15u];name[11]=0;
}

uint32_t ink_factory_bdaddr(uint8_t service,uint32_t function,const void *old_address) {
    uint8_t address[6],any=0,all=255;unsigned i;
    (void)old_address;
    for(i=0;i<6;i++) {address[i]=FACTORY_BLE_ADDRESS[i];any|=address[i];all&=address[i];}
    /* Invalid/unavailable FCFG leaves the stack default intact. Never inject
     * a shared fixed address or clone the address from the backup device. */
    if(!any || all==255u) return 0;
    return GOLD_DIRECT(service,function,address);
}

static void update_device_identity(void) {
    uint8_t name[12],scan[22];
    static const uint8_t tail[9]={5,0x12,0x10,0,0x10,0,2,0x0a,0xc4};
    make_device_name(name);scan[0]=12;scan[1]=9;
    copy_bytes(scan+2,name,11);copy_bytes(scan+13,tail,sizeof(tail));
    /* Both original setters copy the data into their own RAM storage. */
    GOLD_GAP_SET(0x308u,sizeof(scan),scan);
    GOLD_GGS_SET(0u,11u,name);
}

void *ink_pin_open(void *state,const uint32_t *original) {
    uint32_t pins[10];unsigned count=0;
    while(count<7u && (original[count]&255u)!=0xfeu) {pins[count]=original[count];count++;}
    if(count==7u) return GOLD_PIN_OPEN(state,original);
    /* Keep all original panel pin settings and ownership. DIO0 is already
     * in the original table. Added channels start HIGH (all LEDs OFF). */
    pins[count++]=0x80c00001u;pins[count++]=0x80c0000eu;pins[count]=0xfeu;
    return GOLD_PIN_OPEN(state,pins);
}

static void led_apply(uint8_t mask) {
    if(!GOLD_GPIO_HANDLE) return;
    GOLD_GPIO_WRITE(1,(mask&1u)?0u:1u);
    GOLD_GPIO_WRITE(14,(mask&2u)?0u:1u);
    GOLD_GPIO_WRITE(0,(mask&4u)?0u:1u);
}
static void led_update(InkState *s) {
    uint8_t mask=0;uint32_t now=RTC_SECONDS;
    if(s->led_mode && (int32_t)(now-s->led_until)>=0) s->led_mode=0;
    if(s->led_mode==1) mask=s->led_mask;
    else if(s->led_mode==2 && now-s->led_started<3u) mask=(uint8_t)(1u<<(now-s->led_started));
    else if(s->led_mode==3) mask=(now&1u)?0u:4u;
    else if(s->led_policy==1 && s->refresh_active) mask=4u;
    led_apply(mask);
}

void ink_refresh_led(uint32_t pin,uint32_t value) {
    InkState *s=INK_STATE_SLOT;(void)pin;
    if(!s) {led_apply(0);return;}
    s->refresh_active=(uint8_t)!value;led_update(s);
}

static void start_led_test(InkState *s,uint8_t mode,uint8_t mask,uint32_t seconds) {
    s->led_mode=mode;s->led_mask=mask;s->led_started=RTC_SECONDS;
    s->led_until=s->led_started+seconds;led_update(s);
}
