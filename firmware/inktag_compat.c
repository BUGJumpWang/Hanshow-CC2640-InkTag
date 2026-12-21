/* SPDX-License-Identifier: AGPL-3.0-only
 * InkTag protocol 0x10 adapter for the SHA-pinned ihope 2.13-inch image.
 * BLE, RTOS, radio, GPIO/SPI and notification queues call the original binary.
 * Clock-only experimental differential waveforms are in clock_partial.inc.
 * This translation unit has no writable globals.
 */
#include "golden_abi.h"

#define FRAME_MAX 244u
#define PLANE_BYTES 2756u
#define ATTR_COUNT 6u
#define MAX_CONNECTIONS 4u
#define NOTIFY_MARKER 0xf8u
#define INK_EVENT 2u
#define OK 0u
#define UNSUPPORTED 2u
#define INVALID 3u
#define STATE_ERROR 4u
#define BUSY 5u
#define CHECKSUM_ERROR 9u
#define INCOMPATIBLE 10u
#define CLOCK_BASELINE 1u
#define CLOCK_FAULT 2u
#define CLOCK_LAST_PARTIAL 4u
#define CLOCK_DEFERRED_LOW_VOLTAGE 8u
#define CLOCK_SYNC_PENDING 16u

typedef struct PendingRequest {
    struct PendingRequest *next;
    uint16_t length;
    uint8_t session;
    uint8_t data[];
} PendingRequest;

#include "nfc_state.h"

typedef struct InkState {
    Attr attributes[ATTR_COUNT];
    AttrType service;
    CharCfg configurations[MAX_CONNECTIONS];
    CharCfg *configuration_pointer;
    uint16_t connection, frame_size, receive_length, notify_length;
    PendingRequest *queue_head, *queue_tail;
    volatile uint8_t queue_count, working, sleep_pending;
    uint8_t session, response_session, mode, color, transform, scale, week_start, time_valid;
    uint8_t transfer_active, transfer_transaction, format, segments;
    uint8_t last_commit_transaction, last_commit_valid;
    uint8_t led_policy, led_mode, led_mask, refresh_active;
    uint32_t led_started, led_until;
    uint32_t utc, rtc_at_sync, last_render_key, written, total, expected_crc, crc;
    uint32_t transfer_activity, last_offset, last_crc;
    uint16_t last_length;
    int16_t timezone;
    uint8_t receive[FRAME_MAX], notification[FRAME_MAX];
    NfcState *nfc;
    void *nfc_handle;
    uint8_t nfc_uid[7], nfc_present;
    uint8_t clock_partial_enabled,clock_partial_count,clock_partial_limit,clock_partial_flags;
    /* Optional NFC buffers are allocated only after an explicit NFC request. */
} InkState;
typedef char core_state_must_fit_v012_budget[(sizeof(InkState)<=728u)?1:-1];

static const uint8_t service_uuid[16] = {0xec,0x5a,0x67,0x1c,0xc1,0xb6,0x46,0xfb,0x8d,0x91,0x28,0xd8,1,0,0x75,0x62};
static const uint8_t command_uuid[16] = {0xec,0x5a,0x67,0x1c,0xc1,0xb6,0x46,0xfb,0x8d,0x91,0x28,0xd8,2,0,0x75,0x62};
static const uint8_t version_uuid[16] = {0xec,0x5a,0x67,0x1c,0xc1,0xb6,0x46,0xfb,0x8d,0x91,0x28,0xd8,3,0,0x75,0x62};
static const uint8_t primary_uuid[2]={0x00,0x28}, declaration_uuid[2]={0x03,0x28}, cccd_uuid[2]={0x02,0x29};
static const uint8_t command_properties=0x1c, version_properties=0x02;
static const uint8_t version[5]={0x10,0,1,10,1};
static const char board_name[]="cc2640r2_stellar_m3n";
static const char device_name[]="InkTag_0000";

static void copy_bytes(uint8_t *to, const uint8_t *from, unsigned count) { while(count--) *to++=*from++; }
static void zero_bytes(void *buffer, unsigned count) { volatile uint8_t *p=buffer; while(count--) *p++=0; }
static uint16_t get16(const uint8_t *p) { return (uint16_t)p[0] | ((uint16_t)p[1]<<8); }
static uint32_t get32(const uint8_t *p) { return (uint32_t)p[0]|((uint32_t)p[1]<<8)|((uint32_t)p[2]<<16)|((uint32_t)p[3]<<24); }
static void put16(uint8_t *p,uint16_t n) { p[0]=(uint8_t)n; p[1]=(uint8_t)(n>>8); }
static void put32(uint8_t *p,uint32_t n) { put16(p,(uint16_t)n); put16(p+2,(uint16_t)(n>>16)); }
static uint32_t update_crc(uint32_t crc,const uint8_t *data,unsigned length) {
    unsigned bit;
    while(length--) { crc ^= *data++; for(bit=0;bit<8;bit++) crc=(crc>>1)^((crc&1u)?0xedb88320u:0u); }
    return crc;
}
static uint32_t utc_now(InkState *s) {
    uint32_t elapsed;if(!s->time_valid)return 0u;elapsed=(uint32_t)(RTC_SECONDS-s->rtc_at_sync);
    return elapsed>0xffffffffu-s->utc?0xffffffffu:s->utc+elapsed;
}

#include "hardware.inc"
#include "nfc.inc"
#include "telemetry.inc"

static int display_busy(const InkState *s) {return GOLD_EPD_INITIALIZED || s->refresh_active;}
static unsigned status_payload(InkState *s,uint8_t *out) {
    Telemetry sample;zero_bytes(out,25);
    out[0]=1;out[1]=s->mode;out[2]=(s->transfer_active?0x10u:0u)|(display_busy(s)?1u:0u);
    out[3]=s->total?(uint8_t)(s->written*100u/s->total):0;out[6]=0xff;out[7]=0x81;
    sample_telemetry(&sample);out[2]|=sample.flags;put16(out+8,sample.millivolts);
    if(sample.flags&8u)out[7]=(uint8_t)sample.temperature;
    if(s->transfer_active) {out[4]=0x11;out[5]=s->transfer_transaction;}
    put16(out+14,(uint16_t)s->timezone);
    if(s->frame_size<28u)return 16;
    out[16]=0x49;out[17]=0x54;out[18]=0x54;out[19]=1;
    if(out[2]&8u) {out[20]=1;put16(out+21,(uint16_t)((int16_t)(int8_t)out[7]*16));}
    return 25;
}
static void admission_reply(InkState *s,const uint8_t *request,uint8_t status,int with_status) {
    uint8_t framed[30];unsigned length=5;
    framed[0]=NOTIFY_MARKER;framed[1]=s->session;framed[2]=request[0];framed[3]=request[1];framed[4]=status;
    if(with_status)length+=status_payload(s,framed+5);
    GOLD_ENQUEUE(0x10,framed,(uint16_t)length);
}

static uint8_t read_attribute(uint16_t connection,Attr *attribute,uint8_t *value,uint16_t *length,uint16_t offset,uint16_t maximum,uint8_t method);
static uint8_t write_attribute(uint16_t connection,Attr *attribute,uint8_t *value,uint16_t length,uint16_t offset,uint8_t method);
static const ServiceCallbacks callbacks={read_attribute,write_attribute,0};

static void attribute_set(Attr *a,uint8_t width,const uint8_t *uuid,uint8_t permissions,const void *value) {
    a->type.len=width; a->type.uuid=uuid; a->permissions=permissions; a->handle=0; a->value=(uint8_t *)value;
}

uint8_t ink_register(uint32_t services) {
    InkState *s;
    uint8_t original=GOLD_ADD_SERVICE(services);
    INK_STATE_SLOT=0;
    update_device_identity();
    if(original || GOLD_NUM_CONNECTIONS>MAX_CONNECTIONS || !GOLD_NUM_CONNECTIONS) return original;
    s=GOLD_MALLOC(sizeof(*s));
    if(!s) return original;
    zero_bytes(s,sizeof(*s));
    s->connection=0xffff; s->frame_size=20; s->color=2; s->transform=11;s->mode=2;s->week_start=1;s->led_policy=1;
    s->clock_partial_enabled=1;s->clock_partial_limit=0; /* 0: continuous, no count-triggered full */
    s->last_render_key=0xffffffffu; s->configuration_pointer=s->configurations;
    s->service.len=16; s->service.uuid=service_uuid;
    GOLD_CFG_INIT(0xffff,s->configurations);
    attribute_set(s->attributes+0,2,primary_uuid,1,&s->service);
    attribute_set(s->attributes+1,2,declaration_uuid,1,&command_properties);
    attribute_set(s->attributes+2,16,command_uuid,2,s->notification);
    attribute_set(s->attributes+3,2,cccd_uuid,3,&s->configuration_pointer);
    attribute_set(s->attributes+4,2,declaration_uuid,1,&version_properties);
    attribute_set(s->attributes+5,16,version_uuid,1,version);
    INK_STATE_SLOT=s;
    if((uint8_t)GOLD_DIRECT(0x10,0x160bdu,s->attributes,6u,16u,&callbacks)) INK_STATE_SLOT=0;
    return original;
}

static uint8_t read_attribute(uint16_t connection,Attr *attribute,uint8_t *value,uint16_t *length,uint16_t offset,uint16_t maximum,uint8_t method) {
    InkState *s=INK_STATE_SLOT;
    const uint8_t *source;
    unsigned available;
    (void)connection; (void)method;
    *length=0;
    if(!s) return 0x0eu;
    if(attribute==s->attributes+5) {
        source=version; available=sizeof(version);
        if(!offset && maximum>=22) {
            unsigned frame=maximum-2u;
            s->frame_size=(uint16_t)(frame>FRAME_MAX ? FRAME_MAX : frame);
        }
    } else if(attribute==s->attributes+2) { source=s->notification; available=s->notify_length; }
    else return 0x0au;
    if(offset>available) return 7;
    available-=offset; if(available>maximum) return 0x11u;
    copy_bytes(value,source+offset,available); *length=(uint16_t)available; return 0;
}

static uint8_t write_attribute(uint16_t connection,Attr *attribute,uint8_t *value,uint16_t length,uint16_t offset,uint8_t method) {
    InkState *s=INK_STATE_SLOT;
    uint8_t result;
    uint32_t key;
    PendingRequest *request,*next;
    (void)method;
    if(!s) return 0x0eu;
    if(attribute==s->attributes+3) {
        if(offset || length!=2 || get16(value)>1u) return 0x0du;
        if(s->working) return 0x11u;
        if(s->connection!=connection) GOLD_CFG_INIT(0xffff,s->configurations);
        result=GOLD_CFG_WRITE(connection,attribute,value,length,offset,1);
        if(!result) {
            key=ink_irq_lock();
            s->connection=connection; s->session++;
            request=s->queue_head;s->queue_head=0;s->queue_tail=0;s->queue_count=0;
            if(s->transfer_active) s->sleep_pending=1;
            s->transfer_active=0;s->last_commit_valid=0;s->led_mode=0;
            ink_irq_unlock(key);
            while(request) {next=request->next;GOLD_FREE(request);request=next;}
            GOLD_EVENT_POST(GOLD_EPD_EVENT,INK_EVENT);
        }
        return result;
    }
    if(attribute!=s->attributes+2) return 0x0au;
    if(offset) return 0x0bu;
    if(length<3 || length>FRAME_MAX || !value[1]) return 0x0du;
    if(!GOLD_EPD_EVENT) return 0x11u;
    if(connection!=s->connection || GOLD_CFG_READ(connection,s->configurations)!=1u) return 0x0eu;
    if(display_busy(s) && (value[2]==0x10u || !value[2])) {
        /* Status and not-admitted display writes must not sit behind a long
         * pigment update. Do not touch the active request/session or display. */
        if(value[0]==4u && length==3u) {admission_reply(s,value,OK,1);return 0;}
        if(value[0]==6u || value[0]==8u || value[0]==9u || value[0]==10u || value[0]==16u) {admission_reply(s,value,BUSY,0);return 0;}
    }
    if(s->queue_count>=4u)return 0x11u;
    request=GOLD_MALLOC(sizeof(*request)+length);
    if(!request) return 0x11u;
    request->next=0;request->length=length;request->session=s->session;
    copy_bytes(request->data,value,length);
    key=ink_irq_lock();
    if(s->queue_tail) s->queue_tail->next=request;else s->queue_head=request;
    s->queue_tail=request;s->queue_count++;
    ink_irq_unlock(key);
    GOLD_EVENT_POST(GOLD_EPD_EVENT,INK_EVENT);
    return 0;
}

static void queue_packet(InkState *s,const uint8_t *packet,unsigned length) {
    uint8_t framed[100];
    if(length>sizeof(framed)-2u || length>s->frame_size) return;
    framed[0]=NOTIFY_MARKER; framed[1]=s->response_session; copy_bytes(framed+2,packet,length);
    GOLD_ENQUEUE(0x10,framed,(uint16_t)(length+2u));
}
static void respond(InkState *s,uint8_t op,uint8_t transaction,uint8_t status,const uint8_t *payload,unsigned length) {
    uint8_t packet[96], *large;
    if(length+3u>s->frame_size) {status=UNSUPPORTED;payload=0;length=0;}
    if(length>sizeof(packet)-3u) {
        large=GOLD_MALLOC(length+5u);
        if(!large) {respond(s,op,transaction,BUSY,0,0);return;}
        large[0]=NOTIFY_MARKER;large[1]=s->response_session;
        large[2]=op;large[3]=transaction;large[4]=status;
        copy_bytes(large+5,payload,length);GOLD_ENQUEUE(0x10,large,(uint16_t)(length+5u));
        GOLD_FREE(large);return;
    }
    packet[0]=op; packet[1]=transaction; packet[2]=status;
    if(length) copy_bytes(packet+3,payload,length);
    queue_packet(s,packet,length+3u);
}
static void complete(InkState *s,uint8_t op,uint8_t transaction,uint8_t status) {
    uint8_t packet[5]={0xe2,0,0,0,0};
    packet[2]=status; packet[3]=op; packet[4]=transaction; queue_packet(s,packet,sizeof(packet));
}
uint8_t ink_notify(uint8_t parameter,uint8_t length,void *buffer) {
    InkState *s=INK_STATE_SLOT;
    uint8_t *value=buffer;
    if(length<5 || value[0]!=NOTIFY_MARKER) return GOLD_SERIAL_NOTIFY(parameter,length,buffer);
    if(!s || value[1]!=s->session || GOLD_CFG_READ(s->connection,s->configurations)!=1u) return 0;
    s->notify_length=(uint16_t)(length-2u); copy_bytes(s->notification,value+2,s->notify_length);
    return GOLD_CFG_NOTIFY(s->configurations,s->notification,0,s->attributes,6,0xff,read_attribute);
}

static void send_screen(InkState *s,uint8_t op,uint8_t transaction) {
    uint8_t p[17]; zero_bytes(p,sizeof(p));
    p[0]=1;p[1]=0x20;p[3]=s->color;p[4]=s->transform|(s->scale<<4);
    put16(p+5,104);put16(p+7,212);put16(p+13,104);put16(p+15,212);
    respond(s,op,transaction,OK,p,sizeof(p));
}
static void send_time(InkState *s,uint8_t op,uint8_t transaction) {
    uint8_t p[7]; put32(p,utc_now(s));put16(p+4,(uint16_t)s->timezone);p[6]=s->week_start;
    respond(s,op,transaction,OK,p,sizeof(p));
}
static void stop_transfer(InkState *s) {
    if(s->transfer_active) { GOLD_EPD_SLEEP(); GOLD_EPD_INITIALIZED=0; }
    s->transfer_active=0;
}

#include "native_pages.inc"

static void process_request(InkState *s) {
    uint8_t op=s->receive[0], tx=s->receive[1], flags=s->receive[2];
    uint8_t *p=s->receive+3; unsigned n=s->receive_length-3u;
    uint8_t out[80], status=OK;
    uint32_t offset,amount,total,crc; unsigned i;
    zero_bytes(out,sizeof(out));
    /* Current WebUI tags requests with release-v1 0x10. Older protocol-0x10
     * clients used zero. None of this port's commands takes semantic flags. */
    if(flags!=0x10u && flags!=0u) { respond(s,op,tx,INVALID,0,0); return; }
    if((s->clock_partial_flags&CLOCK_FAULT) && (op==9u || op==10u || op==16u || op==18u)) {status=8;goto error;}
    switch(op) {
    case 1:
        if(n) break;
        out[0]=1;out[1]=0x10;put16(out+2,s->frame_size);put16(out+4,(uint16_t)(s->frame_size-7u));
        respond(s,op,tx,OK,out,6);return;
    case 2:
        if(n) break;
        out[0]=1;put32(out+1,0x8c07u); /* Time, screen, images, RGB, NFC Type4/UID/NDEF, LED tests. */
        put16(out+5,0x1fu);put16(out+7,(1u<<1)|(1u<<6));
        put16(out+9,s->frame_size);put16(out+11,(uint16_t)(s->frame_size-7u));
        respond(s,op,tx,OK,out,17);return;
    case 3:
        if(n) break;
        out[0]=1;out[1]=sizeof(board_name)-1;out[2]=sizeof(device_name)-1;
        /* GAPRole_GetParameter(0x304) copies from this original role cache. */
        for(i=0;i<6;i++) {out[5+i]=((volatile const uint8_t *)0x200008ccu)[5u-i];out[4]|=out[5+i];}
        out[4]=out[4]?1u:0u;
        put32(out+11,0x00010a01u);put32(out+15,122792u);
        copy_bytes(out+23,(const uint8_t *)board_name,sizeof(board_name)-1);
        make_device_name(out+23+sizeof(board_name)-1);
        if(23+sizeof(board_name)-1+sizeof(device_name)-1+3>s->frame_size) { status=UNSUPPORTED;goto error; }
        respond(s,op,tx,OK,out,23+sizeof(board_name)-1+sizeof(device_name)-1);return;
    case 4:
        if(n) break;
        i=status_payload(s,out);respond(s,op,tx,OK,out,i);return;
    case 5:
        if(n) break; send_time(s,op,tx);return;
    case 6:
        if(n!=7 || p[6]>1 || (int16_t)get16(p+4)<-840 || (int16_t)get16(p+4)>840) break;
        s->utc=get32(p);s->rtc_at_sync=RTC_SECONDS;s->timezone=(int16_t)get16(p+4);
        s->week_start=p[6];s->time_valid=1;s->clock_partial_flags=(s->clock_partial_flags&CLOCK_FAULT)|CLOCK_SYNC_PENDING;s->last_render_key=0xffffffffu;send_time(s,op,tx);return;
    case 7:
        if(n) break;send_screen(s,op,tx);return;
    case 8:
        if(n!=17 || p[0]!=1 || p[1]!=0x20 || p[2] ||
            (p[3]!=1 && p[3]!=2) || (p[4]>>4)>5 ||
            get16(p+5)!=104 || get16(p+7)!=212 || get16(p+9) || get16(p+11) ||
            get16(p+13)!=104 || get16(p+15)!=212) {status=INCOMPATIBLE;goto error;}
        if(s->transfer_active) {status=BUSY;goto error;}
        s->color=p[3];s->transform=p[4]&15;s->scale=p[4]>>4;s->clock_partial_flags&=(CLOCK_FAULT|CLOCK_SYNC_PENDING);send_screen(s,op,tx);return;
    case 9:
        if(!n || p[0]>3) {status=UNSUPPORTED;goto error;}
        if(p[0]==3) {if(n!=1 && (n!=2 || p[1]!=1)) break;}
        else if(n!=1) break;
        if(s->transfer_active || GOLD_EPD_INITIALIZED) {status=BUSY;goto error;}
        s->mode=p[0];respond(s,op,tx,OK,0,0);render_page(s);complete(s,op,tx,OK);return;
    case 10:
        if(n!=1 || (p[0]!=1 && p[0]!=6)) {status=UNSUPPORTED;goto error;}
        if(s->transfer_active || GOLD_EPD_INITIALIZED) {status=BUSY;goto error;}
        if(p[0]==1 && s->mode==4) {status=UNSUPPORTED;goto error;}
        respond(s,op,tx,OK,0,0);
        if(p[0]==1) render_page(s); else {GOLD_EPD_SLEEP();s->mode=4;}
        complete(s,op,tx,OK);return;
    case 11:
        if(n) break;stop_transfer(s);respond(s,op,tx,OK,0,0);return;
    case 12:
        if(n!=1) break;
        if(p[0]==5) {out[0]=5;out[1]=1;out[2]=s->led_policy;respond(s,op,tx,OK,out,3);return;}
        if(p[0]!=2) {status=UNSUPPORTED;goto error;}
        out[0]=2;out[1]=1;out[2]=s->week_start;respond(s,op,tx,OK,out,4);return;
    case 16:
        if(n!=20 || p[0]!=1) {status=UNSUPPORTED;goto error;}
        if(s->transfer_active || GOLD_EPD_INITIALIZED) {status=BUSY;goto error;}
        total=get32(p+4);
        if(p[3]!=1u || (s->color==1 ? p[1]!=1u : p[1]!=(s->color==4?4u:2u)) ||
            p[2]!=(s->color==1?1u:2u) || get32(p+12)!=PLANE_BYTES ||
            get32(p+16)!=(p[2]==2?PLANE_BYTES:0u) || total!=PLANE_BYTES*p[2]) {status=INCOMPATIBLE;goto error;}
        s->mode=4;s->clock_partial_flags&=CLOCK_FAULT;s->last_commit_valid=0;s->format=p[1];s->segments=p[2];
        s->total=total;s->written=0;s->crc=0xffffffffu;s->expected_crc=get32(p+8);
        s->transfer_transaction=tx;s->transfer_active=1;s->transfer_activity=RTC_SECONDS;s->last_length=0;
        GOLD_EPD_INIT(s->color==4?3u:(s->color==2?2u:1u));
        /* Mono must clear stale red RAM before streaming the black plane. */
        if(s->segments==1) {GOLD_EPD_RED();for(i=0;i<PLANE_BYTES;i++) GOLD_EPD_BYTE(0);}
        GOLD_EPD_BLACK();
        out[0]=1;out[1]=tx;put16(out+2,(uint16_t)(s->frame_size-7u));
        respond(s,op,tx,OK,out,4);return;
    case 17:
        if(!s->transfer_active || tx!=s->transfer_transaction) {status=STATE_ERROR;goto error;}
        if(n<5) break;offset=get32(p);amount=n-4u;
        crc=update_crc(0xffffffffu,p+4,amount);
        if(s->last_length && offset==s->last_offset && amount==s->last_length && crc==s->last_crc) {
            respond(s,op,tx,OK,0,0);return;
        }
        if(offset!=s->written || amount>s->total-s->written ||
            (offset<PLANE_BYTES && offset+amount>PLANE_BYTES)) break;
        if(offset==PLANE_BYTES) GOLD_EPD_RED();
        s->crc=update_crc(s->crc,p+4,amount);
        /* InkTag red and gray planes use 0=ink; ihope's red RAM uses 1=ink.
         * Its gray LUT expects positive planes, so both gray planes invert. */
        if(s->format==4 || (s->format==2 && offset>=PLANE_BYTES))
            for(i=0;i<amount;i++) GOLD_EPD_BYTE((uint8_t)~p[4+i]);
        else GOLD_EPD_WRITE(p+4,(int)amount);
        s->last_offset=offset;s->last_length=(uint16_t)amount;s->last_crc=crc;
        s->written+=amount;s->transfer_activity=RTC_SECONDS;respond(s,op,tx,OK,0,0);return;
    case 18:
        if(n) break;
        if(!s->transfer_active) {
            if(s->last_commit_valid && tx==s->last_commit_transaction) {respond(s,op,tx,OK,0,0);complete(s,op,tx,OK);return;}
            status=STATE_ERROR;goto error;
        }
        if(tx!=s->transfer_transaction || s->written!=s->total) {status=STATE_ERROR;goto error;}
        if((s->crc^0xffffffffu)!=s->expected_crc) {stop_transfer(s);status=CHECKSUM_ERROR;goto error;}
        respond(s,op,tx,OK,0,0);GOLD_EPD_DISPLAY();s->transfer_active=0;
        s->last_commit_transaction=tx;s->last_commit_valid=1;complete(s,op,tx,OK);return;
    case 19:
        if(n) break;
        if(!s->transfer_active || tx!=s->transfer_transaction) {status=STATE_ERROR;goto error;}
        stop_transfer(s);respond(s,op,tx,OK,0,0);return;
    case 20:
        if(n) break;
        out[0]=s->transfer_active;out[1]=1;out[2]=s->transfer_transaction;put32(out+3,s->written);put32(out+7,s->total);
        respond(s,op,tx,OK,out,11);return;
    case 0x24:
        if(n) break;out[0]=1;out[1]=s->led_policy;respond(s,op,tx,OK,out,2);return;
    case 0x25:
        if(n!=2 || p[0]!=1 || (p[1]!=0 && p[1]!=1 && p[1]!=3)) break;
        s->led_policy=p[1];led_update(s);out[0]=1;out[1]=s->led_policy;
        respond(s,op,tx,OK,out,2);return;
    case 0x28:
        if(n) break;nfc_initialize(s);if(!s->nfc) {status=BUSY;goto error;}
        out[0]=1;put16(out+1,s->nfc_present?0x79u:0u);out[9]=1;
        if(s->nfc_present) {put16(out+3,NFC_COMMAND_MASK);put16(out+5,NFC_NDEF_MAX);out[7]=8;out[8]=7;}
        respond(s,op,tx,OK,out,10);return;
    case 0x29:
        if(n) break;nfc_initialize(s);if(!s->nfc) {status=BUSY;goto error;}out[0]=1;out[1]=s->nfc_present;
        out[2]=s->nfc->last_result;out[3]=s->nfc->last_opcode;put32(out+4,s->nfc->last_sequence);
        if(s->nfc_present) {out[8]=7;copy_bytes(out+9,s->nfc_uid,7);}
        out[19]=s->nfc->diagnostic&2u;
        if(s->nfc->ready)out[19]|=8u;
        if(s->nfc->consumed)out[19]|=16u;
        if(s->nfc_handle && !GOLD_PIN_READ(13)) out[19]|=4u;
        respond(s,op,tx,OK,out,20);return;
    case 0x2a:
        if(n) break;nfc_initialize(s);if(!s->nfc) {status=BUSY;goto error;}
        if(!s->nfc_present) {status=UNSUPPORTED;goto error;}
        /* Use a short-lived heap buffer for the possible 195-byte payload. */
        {uint8_t *ndef=GOLD_MALLOC(s->nfc->ndef_length+3u);
         if(!ndef) {status=BUSY;goto error;}
         ndef[0]=1;put16(ndef+1,s->nfc->ndef_length);copy_bytes(ndef+3,s->nfc->ndef,s->nfc->ndef_length);
         respond(s,op,tx,OK,ndef,s->nfc->ndef_length+3u);GOLD_FREE(ndef);return;}
    case 0x2b:
        if(n<3u || p[0]!=1 || get16(p+1)!=n-3u || n-3u>NFC_NDEF_MAX || !nfc_valid_ndef(p+3,n-3u)) break;
        nfc_initialize(s);if(!s->nfc) {status=BUSY;goto error;}
        if(s->transfer_active || s->nfc->tx_busy || s->nfc->write_active ||
           (s->nfc->session_active && (uint32_t)(RTC_SECONDS-s->nfc->activity)<NFC_SESSION_IDLE_SECONDS)) {status=BUSY;goto error;}
        if(!nfc_provision(s)) {status=s->nfc_present?8u:UNSUPPORTED;goto error;}
        copy_bytes(s->nfc->ndef,p+3,n-3u);s->nfc->ndef_length=(uint16_t)(n-3u);
        respond(s,op,tx,OK,0,0);return;
    case 0x7d:
        /* Local maintenance extension: read original/current RF configuration.
         * No standard WebUI command is repurposed. */
        nfc_initialize(s);if(!s->nfc) {status=BUSY;goto error;}
        if(!s->nfc_present) {status=UNSUPPORTED;goto error;}
        if(n) {
            if(n!=23u || !nfc_equal(p,(const uint8_t *)"RFv1",4) || !nfc_equal(p+4,s->nfc_uid,7))break;
            if(s->transfer_active || s->nfc->tx_busy) {status=BUSY;goto error;}
            status=nfc_restore_rf(s,p+11)?OK:8u;respond(s,op,tx,status,0,0);return;
        }
        out[0]=1;out[1]=s->nfc->ready;out[2]=s->nfc->configured;out[3]=s->nfc->regulator;
        copy_bytes(out+4,s->nfc_uid,7);copy_bytes(out+11,s->nfc->original_rf,12);
        copy_bytes(out+23,s->nfc->current_rf,12);
        copy_bytes(out+35,s->nfc->energy,16);respond(s,op,tx,OK,out,51);return;
    case 0x7c:
        if(n) {
            if(n!=3u || p[0]!=1u || p[1]>1u || (p[2]!=0u && p[2]!=1u && p[2]!=5u))break;
            if(s->transfer_active || GOLD_EPD_INITIALIZED) {status=BUSY;goto error;}
            if((s->clock_partial_flags&CLOCK_FAULT) && p[1]) {status=8;goto error;}
            s->clock_partial_enabled=p[1];s->clock_partial_limit=p[2];s->clock_partial_count=0;
            s->clock_partial_flags&=CLOCK_FAULT;s->last_render_key=0xffffffffu;
        }
        out[0]=1;out[1]=s->clock_partial_enabled;out[2]=s->clock_partial_limit;
        out[3]=s->clock_partial_count;out[4]=s->clock_partial_flags;out[5]=10;
        respond(s,op,tx,OK,out,6);return;
    case 0x70:
        if(n) break;out[0]=1;out[1]=3;out[2]=1;out[3]=2;out[4]=5;
        respond(s,op,tx,OK,out,5);return;
    case 0x71:
        if(!n) break;
        if(p[0]==1) {
            if(n!=2 || p[1]>7) break;start_led_test(s,p[1]?1u:0u,p[1],2);
        } else if(p[0]==2) {
            if(n!=1) break;start_led_test(s,2,0,3);
        } else if(p[0]==5) {
            if(n!=2 || p[1]>1) break;start_led_test(s,p[1]?3u:0u,0,30);
        } else {status=UNSUPPORTED;goto error;}
        respond(s,op,tx,OK,0,0);return;
    default:status=UNSUPPORTED;goto error;
    }
    status=INVALID;
error:respond(s,op,tx,status,0,0);
}

uint32_t ink_dispatch(uint32_t events) {
    InkState *s=INK_STATE_SLOT;
    if(!s) return events&1u;
    led_update(s);
    nfc_service(s);
    if(s->nfc && s->nfc->session_active && (uint32_t)(RTC_SECONDS-s->nfc->activity)>=NFC_SESSION_IDLE_SECONDS) {
        s->nfc->tx_busy=0;s->nfc->write_active=0;s->nfc->rx_length=0;
        s->nfc->tx_length=0;s->nfc->tx_position=0;
    }
    if(events&1u) {
        /* Event 0 remains exclusively owned by the original FFF1 parser. */
        s->transfer_active=0;s->mode=4;s->clock_partial_flags&=CLOCK_FAULT;s->last_commit_valid=0;
        if(s->queue_head || s->sleep_pending) GOLD_EVENT_POST(GOLD_EPD_EVENT,INK_EVENT);
        return (s->clock_partial_flags&CLOCK_FAULT)?0u:1u;
    }
    if(s->sleep_pending) {s->sleep_pending=0;GOLD_EPD_SLEEP();GOLD_EPD_INITIALIZED=0;}
    if(s->queue_head) {
        PendingRequest *request;uint32_t key=ink_irq_lock();
        request=s->queue_head;s->queue_head=request->next;
        if(!s->queue_head) s->queue_tail=0;
        s->queue_count--;s->working=1;
        ink_irq_unlock(key);
        s->response_session=request->session;
        s->receive_length=request->length;copy_bytes(s->receive,request->data,request->length);
        GOLD_FREE(request);
        process_request(s);s->working=0;
        if(s->queue_head) GOLD_EVENT_POST(GOLD_EPD_EVENT,INK_EVENT);
        return 0;
    }
    if(s->nfc && s->nfc->action && !s->nfc->tx_busy && s->nfc->tx_position>=s->nfc->tx_length) {
        uint8_t action=s->nfc->action;s->nfc->action=0;
        if(s->transfer_active || GOLD_EPD_INITIALIZED || (s->clock_partial_flags&CLOCK_FAULT)) {s->nfc->last_result=8;return 0;}
        if(action==1u)start_led_test(s,1,2,2);
        else if(action==8u || action==9u)s->mode=4;
        else if(action==12u) {s->utc=s->nfc->action_time;s->rtc_at_sync=RTC_SECONDS;s->time_valid=1;s->clock_partial_flags&=CLOCK_FAULT;s->last_render_key=0xffffffffu;}
        else {s->mode=action==2u?0u:action==3u?1u:action==4u?2u:3u;render_page(s);}
        if(s->nfc->action_sequence)s->nfc->high_sequence=s->nfc->action_sequence;
        s->nfc->last_sequence=s->nfc->action_sequence;s->nfc->last_opcode=action;s->nfc->last_result=2;
    }
    if(s->transfer_active && (uint32_t)(RTC_SECONDS-s->transfer_activity)>=120u) stop_transfer(s);
    if((s->mode==1 || s->mode==2) && s->time_valid && !s->transfer_active && !GOLD_EPD_INITIALIZED) {
        uint32_t key=native_render_key(s);
        if(key!=s->last_render_key) render_native_tick(s);
    }
    return 0;
}
uint32_t ink_event_pend(void *handle,uint32_t and_mask,uint32_t or_mask,uint32_t timeout) {
    InkState *s=INK_STATE_SLOT;
    /* EPD priority 2 can pend before the BLE priority-1 service registers. */
    or_mask|=INK_EVENT;
    if(s) {
        uint32_t next=native_wait_ticks(s);
        if((s->led_mode || s->transfer_active) && next>100000u)next=100000u;
        if(s->nfc && s->nfc->session_active &&
           (s->nfc->tx_busy || s->nfc->write_active || s->nfc->rx_length || s->nfc->tx_position<s->nfc->tx_length)) {
            uint32_t elapsed=(uint32_t)(RTC_SECONDS-s->nfc->activity);
            uint32_t deadline=elapsed>=NFC_SESSION_IDLE_SECONDS?1u:(NFC_SESSION_IDLE_SECONDS-elapsed)*100000u;
            if(deadline<next)next=deadline;
        }
        if(s->nfc && s->nfc->action && next>1000u)next=1000u;
        if(next<timeout)timeout=next;
    }
    return GOLD_EVENT_PEND(handle,and_mask,or_mask,timeout);
}
