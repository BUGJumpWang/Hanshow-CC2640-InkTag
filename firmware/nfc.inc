/* SPDX-License-Identifier: AGPL-3.0-only
 * FM11NC08S, SPI mode 1/MSB first: SSN=4 MOSI=5 SCLK=6 MISO=16 IRQ_N=13.
 * VCC is continuously supplied at 3 V; VOUT feeds CC2640R2F VDDS3.
 * Never write RegulatorConfig (0x0e) or energy EEPROM 0x380..0x39f.
 * RF EEPROM provisioning is confined to three verified pages, on SET_NFC_NDEF.
 * Independent implementation; see THIRD-PARTY.md for reference driver provenance.
 */
static void nfc_service(InkState *s);
static void nfc_pin(InkState *s,uint8_t pin,uint32_t value) {GOLD_PIN_WRITE(s->nfc_handle,pin,value);}
static void nfc_half_cycle(void) {volatile unsigned delay;for(delay=0;delay<8u;delay++) {}}
static uint8_t nfc_spi_byte(InkState *s,uint8_t value) {
    unsigned bit;uint8_t received=0;
    for(bit=0;bit<8u;bit++) {
        nfc_pin(s,6,1);nfc_pin(s,5,(value&128u)?1u:0u);nfc_half_cycle();
        nfc_pin(s,6,0);nfc_half_cycle();
        received=(uint8_t)((received<<1)|GOLD_PIN_READ(16));value=(uint8_t)(value<<1);
    }
    return received;
}
static void nfc_end(InkState *s) {nfc_pin(s,4,1);nfc_pin(s,5,0);nfc_half_cycle();}
static uint8_t nfc_read_register(InkState *s,uint8_t reg) {
    uint8_t value;nfc_pin(s,4,0);nfc_half_cycle();
    nfc_spi_byte(s,(uint8_t)(0x20u|reg));value=nfc_spi_byte(s,0);nfc_end(s);return value;
}
static void nfc_write_register(InkState *s,uint8_t reg,uint8_t value) {
    nfc_pin(s,4,0);nfc_half_cycle();nfc_spi_byte(s,reg);nfc_spi_byte(s,value);nfc_end(s);
}
static void nfc_read_eeprom(InkState *s,uint16_t address,uint8_t *out,unsigned length) {
    nfc_pin(s,4,0);nfc_half_cycle();nfc_spi_byte(s,(uint8_t)(0x60u|(address>>8)));
    nfc_spi_byte(s,(uint8_t)address);while(length--) *out++=nfc_spi_byte(s,0);nfc_end(s);
}
static void nfc_probe(InkState *s) {
    static const uint32_t pins[]={0xa0c00004u,0xa0800005u,0xa0800006u,0x80002010u,0x8000200du,0xfeu};
    uint8_t first[9],second[9],any=0,all=255;unsigned i;
    s->nfc_present=0;zero_bytes(s->nfc_uid,sizeof(s->nfc_uid));
    if(!s->nfc_handle) s->nfc_handle=GOLD_PIN_OPEN(s->nfc->pin_state,pins);
    if(!s->nfc_handle) return;
    nfc_read_eeprom(s,0,first,9);nfc_read_eeprom(s,0,second,9);
    for(i=0;i<9u;i++) {if(first[i]!=second[i]) return;any|=first[i];all&=first[i];}
    if(!any || all==255u || first[3]!=(uint8_t)(0x88u^first[0]^first[1]^first[2]) ||
        first[8]!=(uint8_t)(first[4]^first[5]^first[6]^first[7])) return;
    any=nfc_read_register(s,14);if(any==255u)return;s->nfc->regulator=any;
    copy_bytes(s->nfc_uid,first,3);copy_bytes(s->nfc_uid+3,first+4,4);s->nfc_present=1;
}
void ink_nfc_irq(void *handle,uint8_t pin) {
    InkState *s=INK_STATE_SLOT;
    if(s && s->nfc && handle==s->nfc_handle && pin==13u && GOLD_EPD_EVENT) {
        s->nfc->diagnostic|=2u;GOLD_EVENT_POST(GOLD_EPD_EVENT,INK_EVENT);
    }
}
/* Called from the original EPD millisecond-delay entry using a tail branch.
 * Yield the original Task_sleep in <=10 ms slices while the NFC driver is armed.
 * No RF polling: service checks IRQ_N before touching the contact interface.
 */
void ink_epd_delay(uint32_t milliseconds) {
    InkState *s=INK_STATE_SLOT;uint32_t slice;
    if(!milliseconds || !s || !s->nfc || !s->nfc->ready || s->nfc->servicing) {GOLD_TASK_SLEEP(milliseconds*1000u/GOLD_TICK_US);return;}
    while(milliseconds) {
        nfc_service(s);slice=milliseconds>10u?10u:milliseconds;
        GOLD_TASK_SLEEP(slice*1000u/GOLD_TICK_US);milliseconds-=slice;
    }
}
static int nfc_equal(const uint8_t *a,const uint8_t *b,unsigned n) {while(n--) if(*a++!=*b++) return 0;return 1;}
static void nfc_default_ndef(InkState *s) {
    static const uint8_t uri[]="solar2ain.github.io/ink-tag/";NfcState *f=s->nfc;
    f->ndef[0]=0xd1;f->ndef[1]=1;f->ndef[2]=sizeof(uri);f->ndef[3]='U';f->ndef[4]=4;
    copy_bytes(f->ndef+5,uri,sizeof(uri)-1u);f->ndef_length=sizeof(uri)+4u;
}
static void nfc_desired_rf(const uint8_t *old,uint8_t *out) {
    copy_bytes(out,old,12);
    out[0]=0x44;out[1]=0;out[2]=4;out[3]=0x20;
    out[4]=5;out[5]=0x72;out[6]&=(uint8_t)~12u;
    out[8]=0x80;out[9]=0xe0;out[10]=0;
}
static void nfc_reset_session(InkState *s) {
    NfcState *f=s->nfc;f->rx_length=0;f->tx_length=0;f->tx_position=0;
    f->app_selected=0;f->file=0;f->rx_block=0;f->tx_block=0;f->last_length=0;
    f->tx_busy=0;f->write_active=0;f->session_active=1;f->consumed=0;f->activity=RTC_SECONDS;
    f->frame_payload=nfc_read_register(s,6)>>4;
    f->frame_payload=f->frame_payload==0u?13u:f->frame_payload==1u?21u:29u;
}
static int nfc_arm(InkState *s) {
    NfcState *f=s->nfc;
    if(GOLD_PIN_CALLBACK(s->nfc_handle,ink_nfc_irq)) return 0;
    /* Mask Active/RxStart/FIFO/TxDone: contact reads during RF reception
     * can reset RX under continuous VCC. A latched TxDone must not cause
     * a contact read while the reader starts its next valid RF frame. */
    nfc_write_register(s,10,0xff);nfc_write_register(s,11,0xff);nfc_write_register(s,12,0xc7);
    nfc_write_register(s,13,(uint8_t)(f->current_rf[6]&~12u));
    nfc_write_register(s,1,0xff);nfc_read_register(s,7);
    if(GOLD_PIN_IRQ(s->nfc_handle,0x8005000du)) return 0;
    f->irq_armed=1;f->ready=1;
    nfc_write_register(s,10,0xee);return 1;
}
static void nfc_initialize(InkState *s) {
    NfcState *f=s->nfc;uint8_t want[12];uint32_t heap[3];
    if(!f) {
        /* NFC must not prevent BLE service registration or consume the last
         * request/stack headroom. 1024 bytes is a conservative floor, not a
         * guarantee of the full BLE stack worst-case allocation requirement. */
        GOLD_HEAP_STATS(heap);
        if(heap[1]<sizeof(*f)+1024u+8u || heap[2]<sizeof(*f)) return;
        f=GOLD_MALLOC(sizeof(*f));if(!f)return;
        zero_bytes(f,sizeof(*f));s->nfc=f;
    }
    if(f->ready) return;
    nfc_probe(s);if(!s->nfc_present) {f->started=0;return;}
    if(!f->started) {
        nfc_read_eeprom(s,0x390,f->energy,16);nfc_read_eeprom(s,0x3a0,f->original_rf,4);
        nfc_read_eeprom(s,0x3b0,f->original_rf+4,8);copy_bytes(f->current_rf,f->original_rf,12);
        f->started=1;nfc_default_ndef(s);
    }
    nfc_desired_rf(f->current_rf,want);
    if(nfc_equal(want,f->current_rf,12)) nfc_arm(s);
}
static int nfc_write_page(InkState *s,uint16_t address,const uint8_t *data) {
    uint8_t check[4],irq;
    /* No generic EEPROM writer: only these three RF protocol pages are legal. */
    if(address!=0x3a0u && address!=0x3b0u && address!=0x3b4u) return 0;
    nfc_write_register(s,9,0);
    nfc_pin(s,4,0);nfc_spi_byte(s,0xce);nfc_spi_byte(s,0x55);nfc_end(s);
    nfc_pin(s,4,0);nfc_spi_byte(s,(uint8_t)(0x40u|(address>>8)));nfc_spi_byte(s,(uint8_t)address);
    nfc_spi_byte(s,data[0]);nfc_spi_byte(s,data[1]);nfc_spi_byte(s,data[2]);nfc_spi_byte(s,data[3]);nfc_end(s);
    GOLD_TASK_SLEEP(15000u/GOLD_TICK_US);
    irq=nfc_read_register(s,9);nfc_write_register(s,9,0);
    if((irq&0xc0u)!=0x80u) return 0;
    nfc_read_eeprom(s,address,check,4);return nfc_equal(check,data,4);
}
static int nfc_provision(InkState *s) {
    NfcState *f=s->nfc;uint8_t current[12],want[12],energy[16],regulator;unsigned i;
    if(f->ready) return 1;
    nfc_initialize(s);if(!s->nfc_present) return 0;if(f->ready)return 1;
    /* Configure only while the contactless exchange is idle. */
    if(nfc_read_register(s,3)&3u) return 0;
    regulator=nfc_read_register(s,14);
    nfc_read_eeprom(s,0x3a0,current,4);nfc_read_eeprom(s,0x3b0,current+4,8);
    nfc_desired_rf(current,want);
    for(i=0;i<3;i++) if(!nfc_equal(current+i*4,want+i*4,4)) {
        if(!nfc_write_page(s,(uint16_t)(i?0x3acu+i*4u:0x3a0u),want+i*4)) {
            nfc_read_eeprom(s,0x3a0,f->current_rf,4);nfc_read_eeprom(s,0x3b0,f->current_rf+4,8);return 0;
        }
        copy_bytes(f->current_rf+i*4,want+i*4,4);
    }
    nfc_read_eeprom(s,0x390,energy,16);
    if(!nfc_equal(energy,f->energy,16) || regulator!=nfc_read_register(s,14)) return 0;
    copy_bytes(f->current_rf,want,12);f->configured=1;return nfc_arm(s);
}
/* Local maintenance restores only the three RF pages from a host snapshot.
 * UID is checked by the command handler; energy and user EEPROM remain intact. */
static int nfc_restore_rf(InkState *s,const uint8_t *rf) {
    NfcState *f=s->nfc;uint8_t want[12];unsigned i;
    GOLD_PIN_IRQ(s->nfc_handle,0x8000000du);f->ready=0;f->irq_armed=0;
    f->action=0;f->session_active=0;f->tx_busy=0;f->write_active=0;
    nfc_write_register(s,10,0xff);
    for(i=0;i<3u;i++) if(!nfc_equal(f->current_rf+4u*i,rf+4u*i,4)) {
        if(!nfc_write_page(s,(uint16_t)(i?0x3acu+i*4u:0x3a0u),rf+i*4u))return 0;
        copy_bytes(f->current_rf+4u*i,rf+4u*i,4);
    }
    nfc_write_register(s,13,rf[6]);
    f->configured=!nfc_equal(f->current_rf,f->original_rf,12);
    nfc_desired_rf(rf,want);
    if(nfc_equal(want,rf,12))return nfc_arm(s);
    return 1;
}
/* Complete, unchunked NDEF records only; bounded type/id/payload lengths. */
static int nfc_valid_ndef(const uint8_t *p,unsigned n) {
    unsigned at=0,records=0,types,ids,payload,header;
    if(!n) return 1;
    while(at<n) {
        header=p[at++];if((header&0x20u) || (header&7u)==7u || !!(header&0x80u)!=!records || at>=n) return 0;
        types=p[at++];ids=0;
        if(header&0x10u) {if(at>=n)return 0;payload=p[at++];}
        else {if(n-at<4u)return 0;payload=((unsigned)p[at]<<24)|((unsigned)p[at+1]<<16)|((unsigned)p[at+2]<<8)|p[at+3];at+=4;}
        if(header&8u) {if(at>=n)return 0;ids=p[at++];}
        if(types+ids>n-at || payload>n-at-types-ids || (header&7u)==6u) return 0;
        if(!(header&7u) && (types || ids || payload)) return 0;
        at+=types+ids+payload;records++;
        if(header&0x40u) return at==n;
    }
    return 0;
}
static int nfc_hex(uint8_t c) {if(c>='0'&&c<='9')return c-'0';if(c>='A'&&c<='F')return c-'A'+10;if(c>='a'&&c<='f')return c-'a'+10;return -1;}
static int nfc_hex_value(const uint8_t *p,unsigned n,uint32_t *out) {
    uint32_t v=0;int x;while(n--) {x=nfc_hex(*p++);if(x<0)return 0;v=(v<<4)|(unsigned)x;}*out=v;return 1;
}
static void nfc_touch_command(InkState *s) {
    NfcState *f=s->nfc;const uint8_t *text;unsigned n,lang,payload;uint32_t sequence,op,crc,value=0;
    /* InkTag IKNC1 commands in one UTF-8 well-known Text record. */
    if(f->consumed || f->ndef_length<7u || f->ndef[0]!=0xd1u || f->ndef[1]!=1u || f->ndef[3]!='T' || (f->ndef[4]&0x80u)) return;
    lang=f->ndef[4]&63u;if(f->ndef[2]<1u+lang)return;
    n=f->ndef[2]-1u-lang;text=f->ndef+5u+lang;
    if(n<5u || !nfc_equal(text,(const uint8_t *)"IKNC1",5)) return;
    f->consumed=1;f->last_result=3;
    if(n<27u || n>43u || text[5]!=':' || text[14]!=':' || text[17]!=':' || text[n-9u]!=':' || ((n-27u)&1u))return;
    if(!nfc_hex_value(text+6,8,&sequence) || !nfc_hex_value(text+15,2,&op) || !nfc_hex_value(text+n-8,8,&crc))return;
    f->last_sequence=sequence;f->last_opcode=(uint8_t)op;
    if((update_crc(0xffffffffu,text,n-8u)^0xffffffffu)!=crc) {f->last_result=4;return;}
    payload=(n-27u)/2u;
    if(op>12u || !(NFC_COMMAND_MASK&(1u<<op))) {f->last_result=6;return;}
    if((op==12u?payload!=4u:payload!=0u) || (payload && !nfc_hex_value(text+18,8,&value))) return;
    if(sequence && f->high_sequence && (int32_t)(sequence-f->high_sequence)<=0) {f->last_result=5;return;}
    if(s->transfer_active || s->working || GOLD_EPD_INITIALIZED || f->action) {f->last_result=8;return;}
    if(op==12u) { /* Payload byte order follows the WebUI's little-endian SET_TIME. */
        f->action_time=((value&255u)<<24)|((value&0xff00u)<<8)|((value>>8)&0xff00u)|(value>>24);
    }
    f->action_sequence=sequence;
    f->action=(uint8_t)op;f->last_result=1;GOLD_EVENT_POST(GOLD_EPD_EVENT,INK_EVENT);
}
static uint16_t nfc_be16(const uint8_t *p) {return (uint16_t)(((uint16_t)p[0]<<8)|p[1]);}
static void nfc_apdu(InkState *s) {
    static const uint8_t aid[7]={0xd2,0x76,0,0,0x85,1,1};
    static const uint8_t cc[15]={0,15,0x20,0,192,0,192,4,6,0xe1,4,0,194,0,0};
    NfcState *f=s->nfc;uint8_t *p=f->rx;unsigned n=f->rx_length,offset,length=0,i,new_length;uint16_t sw=0x6d00;
    f->tx_length=0;f->tx_position=0;
    if(n<4) {sw=0x6700;goto done;}if(p[0]) {sw=0x6e00;goto done;}
    if(p[1]==0xa4) {
        sw=0x6a82;
        if(n>=12u && p[2]==4 && p[3]==0 && p[4]==7 && (n==12u || (n==13u && !p[12])) && nfc_equal(p+5,aid,7)) {
            f->app_selected=1;f->file=0;sw=0x9000;
        } else if(f->app_selected && n==7 && p[2]==0 && (p[3]==0 || p[3]==12) && p[4]==2 && p[5]==0xe1 && (p[6]==3 || p[6]==4)) {
            f->file=p[6];sw=0x9000;
        } else {f->file=0;if(p[2]==4)f->app_selected=0;}
    } else if(p[1]==0xb0) {
        if(n!=5u) {sw=0x6700;goto done;}
        if(!f->app_selected || !f->file) {sw=0x6986;goto done;}
        offset=nfc_be16(p+2);length=p[4]?p[4]:256u;
        new_length=f->file==3u?15u:2u+(f->write_active?0u:f->ndef_length);
        if(offset>new_length) {sw=0x6b00;length=0;goto done;}
        if(length>192u)length=192u;
        sw=length>new_length-offset?0x6282:0x9000;
        if(length>new_length-offset)length=new_length-offset;
        for(i=0;i<length;i++) f->tx[i]=f->file==3u?cc[offset+i]:
            offset+i==0u?(uint8_t)(f->ndef_length>>8):offset+i==1u?(uint8_t)f->ndef_length:f->ndef[offset+i-2u];
        if(f->write_active && f->file==4u) for(i=0;i<length;i++) f->tx[i]=0;
        if(f->file==4u && offset+length>2u)nfc_touch_command(s);
    } else if(p[1]==0xd6) {
        if(n<5u || p[4]!=n-5u || !p[4]) {sw=0x6700;goto done;}
        if(!f->app_selected || f->file!=4u) {sw=0x6986;goto done;}
        offset=nfc_be16(p+2);new_length=n-5u;sw=0x9000;
        if(offset==0u && new_length>=2u) {
            i=nfc_be16(p+5);
            if(i>NFC_NDEF_MAX) {sw=0x6a84;goto done;}
            if(!i && new_length==2u) {f->write_active=1;zero_bytes(f->coverage,24);goto done;}
            if(new_length==i+2u && nfc_valid_ndef(p+7,i)) {copy_bytes(f->ndef,p+7,i);f->ndef_length=i;f->write_active=0;goto done;}
            if(new_length==2u && f->write_active) {
                for(offset=0;offset<i;offset++) if(!(f->coverage[offset>>3]&(1u<<(offset&7u)))) {sw=0x6985;goto done;}
                if(!nfc_valid_ndef(f->stage,i)) {sw=0x6a80;goto done;}
                copy_bytes(f->ndef,f->stage,i);f->ndef_length=i;f->write_active=0;goto done;
            }
            sw=0x6a80;
        } else if(offset>=2u && f->write_active && offset-2u+new_length<=NFC_NDEF_MAX) {
            copy_bytes(f->stage+offset-2u,p+5,new_length);
            for(i=offset-2u;i<offset-2u+new_length;i++) f->coverage[i>>3]|=(uint8_t)(1u<<(i&7u));
        } else sw=0x6b00;
    }
done:
    f->tx[length]=(uint8_t)(sw>>8);f->tx[length+1]=(uint8_t)sw;f->tx_length=(uint16_t)(length+2u);f->rx_length=0;
}
static void nfc_transmit(InkState *s,const uint8_t *frame,unsigned length) {
    NfcState *f=s->nfc;unsigned i;
    if(!length || length>30u) return;
    copy_bytes(f->last_frame,frame,length);f->last_length=(uint8_t)length;
    nfc_write_register(s,1,0xff);nfc_pin(s,4,0);nfc_spi_byte(s,0x80);
    for(i=0;i<length;i++) nfc_spi_byte(s,frame[i]);nfc_end(s);
    nfc_write_register(s,4,0x55);f->tx_busy=1;
    /* At most 32 RF bytes including CRC, 106 kbit/s only (ATS TA=0x80).
     * Yield a conservative 5 ms transmit guard without reading MainIrq;
     * a pending next RxDone will be handled when this task resumes. */
    GOLD_TASK_SLEEP(5000u/GOLD_TICK_US);f->tx_busy=0;
}
static void nfc_send_next(InkState *s) {
    NfcState *f=s->nfc;uint8_t frame[30];unsigned amount=f->tx_length-f->tx_position;
    if(amount>f->frame_payload)amount=f->frame_payload;
    frame[0]=(uint8_t)(2u|f->tx_block|(amount<f->tx_length-f->tx_position?16u:0u));
    copy_bytes(frame+1,f->tx+f->tx_position,amount);f->tx_position+=(uint16_t)amount;
    nfc_transmit(s,frame,amount+1u);f->rx_block=f->tx_block^1u;
}
static void nfc_frame(InkState *s,unsigned n) {
    NfcState *f=s->nfc;uint8_t pcb=f->frame[0],response;unsigned skip=1;
    if(n<3u)return;n-=2u; /* FM11NC08S FIFO includes the RF CRC_A bytes. */
    if((pcb&0xe6u)==2u) {
        if(pcb&12u)return; /* ATS advertises neither NAD nor CID. */
        if((pcb&1u)!=f->rx_block) {if(f->last_length)nfc_transmit(s,f->last_frame,f->last_length);return;}
        if(n<skip || n-skip>sizeof(f->rx)-f->rx_length) {f->rx_length=0;response=(uint8_t)(0xb2u|f->rx_block);nfc_transmit(s,&response,1);return;}
        copy_bytes(f->rx+f->rx_length,f->frame+skip,n-skip);f->rx_length+=(uint16_t)(n-skip);
        f->rx_block^=1u;
        if(pcb&16u) {response=(uint8_t)(0xa2u|f->rx_block);nfc_transmit(s,&response,1);return;}
        f->tx_block=pcb&1u;nfc_apdu(s);nfc_send_next(s);
    } else if((pcb&0xe6u)==0xa2u) {
        if(n!=1u)return;
        if((pcb&1u)==f->tx_block) {if(f->last_length)nfc_transmit(s,f->last_frame,f->last_length);}
        else if(f->tx_position<f->tx_length) {f->tx_block^=1u;nfc_send_next(s);}
        else if(pcb&16u) {response=(uint8_t)(0xa2u|f->tx_block);nfc_transmit(s,&response,1);}
    } else if(pcb==0xc2u && n==1u) {
        response=0xc2;nfc_transmit(s,&response,1);f->session_active=0;f->write_active=0;f->rx_length=0;
    }
}
static void nfc_service(InkState *s) {
    NfcState *f=s->nfc;uint8_t irq,aux,count;unsigned loops,i;
    if(!f || !f->ready || f->servicing)return;
    f->servicing=1;
    for(loops=0;loops<4u && !GOLD_PIN_READ(13);loops++) {
        irq=nfc_read_register(s,7);
        if(irq==255u) {f->ready=0;s->nfc_present=0;zero_bytes(s->nfc_uid,7);GOLD_PIN_IRQ(s->nfc_handle,0x8000000du);break;}
        if(!irq)break;
        if(irq&8u)f->tx_busy=0;
        if(irq&1u) {
            aux=nfc_read_register(s,9);
            if(aux&0x38u) {f->rx_length=0;f->write_active=0;nfc_write_register(s,1,0xff);continue;}
        }
        if(irq&0x40u)nfc_reset_session(s);
        if(irq&0x10u) {
            if(!f->session_active) nfc_reset_session(s);
            count=nfc_read_register(s,2);
            if(count<3u || count>32u) {f->rx_length=0;nfc_write_register(s,1,0xff);continue;}
            nfc_pin(s,4,0);nfc_spi_byte(s,0xa0);
            for(i=0;i<count;i++)f->frame[i]=nfc_spi_byte(s,0);nfc_end(s);
            f->activity=RTC_SECONDS;nfc_frame(s,count);
        }
    }
    f->servicing=0;
}
