/* SPDX-License-Identifier: AGPL-3.0-only
 * Native 212x104 reference layouts. Streaming two pigment planes, no framebuffer.
 * Font bitmap data is separately OFL-1.1; calendar facts are generated from ICU.
 */
#include "page_font.inc"
#include "page_ascii.inc"
#include "lunar_table.inc"
typedef struct {uint16_t year;uint8_t month,day,weekday,days;uint32_t day_number;} Date;
typedef struct {
    uint32_t seconds;
    Telemetry telemetry;
    uint8_t cal[10],valid,first,rows;
    char id[5];
} PageContext;
static unsigned leap_year(unsigned year) {return !(year%4u) && (year%100u || !(year%400u));}
static Date date_from_seconds(uint32_t seconds) {
    static const uint8_t days[]={31,28,31,30,31,30,31,31,30,31,30,31};
    Date d;uint32_t rest=seconds/86400u;unsigned count;
    d.day_number=rest;d.weekday=(uint8_t)((rest+4u)%7u);d.year=1970;
    for(;;) {count=leap_year(d.year)?366u:365u;if(rest<count)break;rest-=count;d.year++;}
    d.month=1;
    for(;;) {count=days[d.month-1]+(d.month==2?leap_year(d.year):0u);if(rest<count)break;rest-=count;d.month++;}
    d.day=(uint8_t)(rest+1u);d.days=(uint8_t)count;return d;
}
void ink_lunar_from_day(uint32_t day,uint8_t *out) {
    int32_t rest;
    unsigned year,index,leap,count,length,month;uint32_t code;
    zero_bytes(out,3);
    if(day>0xffffffffu/86400u)return;
    rest=(int32_t)day-LUNAR_BASE_DAY;
    for(year=0;year<sizeof(lunar_year_codes)/sizeof(lunar_year_codes[0]);year++) {
        code=lunar_year_codes[year];leap=code>>13;count=leap?13u:12u;length=29u*count;
        for(index=0;index<count;index++)length+=(code>>index)&1u;
        if((uint32_t)rest<length)break;rest-=(int32_t)length;
    }
    if(year==sizeof(lunar_year_codes)/sizeof(lunar_year_codes[0]))return;
    for(index=0,month=1;index<count;index++) {
        length=29u+((code>>index)&1u);
        if((uint32_t)rest<length) {out[0]=(uint8_t)month;out[1]=(uint8_t)(rest+1);out[2]=(uint8_t)(leap && index==leap);return;}
        rest-=(int32_t)length;if(!leap || index!=leap-1u)month++;
    }
}
void ink_calendar_fields(uint32_t seconds,uint8_t *out) {
    Date d=date_from_seconds(seconds);
    zero_bytes(out,10);put16(out,d.year);out[2]=d.month;out[3]=d.day;out[4]=d.weekday;out[5]=d.days;
    ink_lunar_from_day(d.day_number,out+6);
}
static int page_local_seconds(InkState *s,uint32_t *seconds) {
    int64_t value;
    if(!s->time_valid)return 0;
    value=(int64_t)utc_now(s)+(int32_t)s->timezone*60;
    if(value<0 || value>0xffffffffu)return 0;
    *seconds=(uint32_t)value;return 1;
}
static uint32_t native_render_key(InkState *s) {
    uint32_t seconds;
    return page_local_seconds(s,&seconds)?seconds/(s->mode==1?3600u:60u):0xfffffffeu;
}
static void inverse_coordinate(InkState *s,unsigned tx,unsigned ty,unsigned *x,unsigned *y) {
    if(s->transform&4u)tx=103u-tx;
    if(s->transform&8u)ty=211u-ty;
    switch(s->transform&3u) {
    case 1:*x=ty;*y=103u-tx;break;
    case 2:*x=103u-tx;*y=211u-ty;break;
    case 3:*x=211u-ty;*y=tx;break;
    default:*x=tx;*y=ty;break;
    }
    /* The reference artwork is landscape; portrait transforms rotate it intact. */
    if(!(s->transform&1u)) {tx=*x;*x=*y;*y=103u-tx;}
}
static int box(unsigned x,unsigned y,int left,int top,unsigned width,unsigned height) {
    return (int)x>=left && (int)y>=top && x<(unsigned)(left+(int)width) && y<(unsigned)(top+(int)height);
}
static int glyph(unsigned x,unsigned y,int left,int top,unsigned width,unsigned height,uint16_t code) {
    unsigned first=0,last=sizeof(page_font_codes)/sizeof(page_font_codes[0]),middle,source_width,column,row;
    if(!box(x,y,left,top,width,height))return 0;
    column=(x-(unsigned)left)*5u/width;row=(y-(unsigned)top)*7u/height;
    if(code>='0' && code<='9')return (digit_columns[code-'0'][column]>>row)&1u;
    if(code>='A' && code<='Z')return (letter_columns[code-'A'][column]>>row)&1u;
    while(first<last) {middle=(first+last)/2u;if(page_font_codes[middle]<code)first=middle+1u;else last=middle;}
    if(first>=sizeof(page_font_codes)/sizeof(page_font_codes[0]) || page_font_codes[first]!=code)return 0;
    source_width=code<128u || code==0xb0u?5u:10u;
    return (page_font_rows[first][(y-(unsigned)top)*10u/height]>>(9u-(x-(unsigned)left)*source_width/width))&1u;
}
static int ascii_text(unsigned x,unsigned y,int left,int top,unsigned width,unsigned height,const char *text) {
    unsigned index;
    if((int)x<left || (int)y<top || y>=(unsigned)(top+(int)height))return 0;
    index=(x-(unsigned)left)/(width+1u);
    while(index && *text) {text++;index--;}
    return *text && glyph(x,y,left+(int)((x-(unsigned)left)/(width+1u)*(width+1u)),top,width,height,(uint8_t)*text);
}
static int number(unsigned x,unsigned y,int left,int top,unsigned width,unsigned height,unsigned value,unsigned digits) {
    unsigned index,divisor=1,i;
    if(!box(x,y,left,top,digits*(width+1u),height))return 0;
    index=(x-(unsigned)left)/(width+1u);
    for(i=index+1u;i<digits;i++)divisor*=10u;
    return glyph(x,y,left+(int)(index*(width+1u)),top,width,height,(uint16_t)('0'+value/divisor%10u));
}
static uint16_t chinese_digit(unsigned value) {
    static const uint16_t codes[]={0x65e5,0x4e00,0x4e8c,0x4e09,0x56db,0x4e94,0x516d,0x4e03,0x516b,0x4e5d,0x5341};
    return codes[value<=10u?value:0u];
}
static int seven_segment(unsigned x,unsigned y,int left,int top,unsigned width,unsigned height,unsigned value) {
    static const uint8_t masks[]={0x3f,6,0x5b,0x4f,0x66,0x6d,0x7d,7,0x7f,0x6f,0x40};
    unsigned dx,dy,middle=height/2u,mask;
    if(!box(x,y,left,top,width,height) || value>10u)return 0;
    dx=x-(unsigned)left;dy=y-(unsigned)top;mask=masks[value];
    if((mask&1u) && dy<3u && dx>=3u-dy && dx<width-3u+dy)return 1;
    if((mask&0x40u) && dy>=middle-1u && dy<=middle+1u && dx>=2u && dx<width-2u)return 1;
    if((mask&8u) && dy>=height-3u && dx>=dy-(height-3u)+1u && dx<width-(dy-(height-3u)+1u))return 1;
    if(dy>=3u && dy<middle-1u) {if((mask&0x20u) && dx<3u)return 1;if((mask&2u) && dx>=width-3u)return 1;}
    if(dy>middle+1u && dy<height-3u) {if((mask&0x10u) && dx<3u)return 1;if((mask&4u) && dx>=width-3u)return 1;}
    return 0;
}
static unsigned sensors_pixel(const PageContext *p,unsigned x,unsigned y) {
    int temperature=p->telemetry.temperature;
    if(box(x,y,194,4,14,8)) {
        if(x==194u || x==207u || y==4u || y==11u)return p->telemetry.millivolts && p->telemetry.millivolts<2200u?2u:1u;
        if(p->telemetry.flags&4u) {
            if(y>=6u && y<=9u && x>=196u && x<196u+p->telemetry.bars*2u)return 1;
        } else if(glyph(x,y,198,3,5,10,'?'))return 1;
    }
    if(box(x,y,208,6,2,4))return 1;
    if(p->telemetry.flags&8u) {
        if(temperature<0 && glyph(x,y,160,3,5,10,'-'))return 1;
        if(number(x,y,167,3,5,10,(unsigned)(temperature<0?-temperature:temperature),2))return 1;
    } else if(ascii_text(x,y,167,3,5,10,"--"))return 1;
    if((box(x,y,180,3,3,3) && !(x==181u && y==4u)) || glyph(x,y,185,3,5,10,'C'))return 1;
    return 0;
}
static unsigned footer_pixel(const PageContext *p,unsigned x,unsigned y) {
    unsigned at=51,month=p->cal[6],day=p->cal[7];uint16_t first,second;
    if(y==87u)return 1;
    if(ascii_text(x,y,4,92,5,10,"["))return 1;
    if(ascii_text(x,y,10,92,5,10,p->id))return 1;
    if(glyph(x,y,34,92,5,10,']'))return 1;
    if(box(x,y,171,91,38,11) && (x==171u || x==208u || y==91u || y==101u))return 2;
    if(ascii_text(x,y,173,93,5,7,"INKTAG"))return 2;
    if(!p->valid) {
        if(glyph(x,y,51,91,10,10,0x672a) || glyph(x,y,62,91,10,10,0x6821) || glyph(x,y,73,91,10,10,0x65f6))return 2;
        return 0;
    }
    if(!month || !day)return 0;
    if(p->cal[8]) {if(glyph(x,y,at,91,10,10,0x95f0))return 2;at+=10;}
    first=month==11u?0x51acu:month==12u?0x814au:month==1u?0x6b63u:chinese_digit(month);
    if(glyph(x,y,at,91,10,10,first))return 2;at+=10;
    if(glyph(x,y,at,91,10,10,0x6708))return 1;at+=10;
    first=day<=10u?0x521du:day<20u?0x5341u:day==20u?0x4e8cu:day<30u?0x5effu:0x4e09u;
    second=day==10u || day==20u || day==30u?0x5341u:chinese_digit(day%10u);
    if(glyph(x,y,at,91,10,10,first) || glyph(x,y,at+10u,91,10,10,second))return 2;
    return 0;
}
static unsigned clock_time_pixel(uint32_t seconds,unsigned x,unsigned y) {
    unsigned hours=seconds/3600u%24u,minutes=seconds/60u%60u;
    if(y<31u || y>=74u || x<58u || x>=158u)return 0;
    return seven_segment(x,y,58,31,20,43,hours/10u) || seven_segment(x,y,82,31,20,43,hours%10u) ||
           seven_segment(x,y,114,31,20,43,minutes/10u) || seven_segment(x,y,138,31,20,43,minutes%10u) ||
           box(x,y,106,41,3,4) || box(x,y,106,61,3,4);
}
static unsigned clock_pixel(const PageContext *p,unsigned x,unsigned y) {
    unsigned week=p->cal[4];
    unsigned c;
    if(y==17u)return 1;
    if(y<17u) {
    c=sensors_pixel(p,x,y);if(c)return c;
    if((p->valid?number(x,y,3,3,6,10,get16(p->cal),4):ascii_text(x,y,3,3,6,10,"----")) ||
       (p->valid?number(x,y,p->cal[2]<10u?46:43,3,6,10,p->cal[2],p->cal[2]<10u?1:2):ascii_text(x,y,43,3,6,10,"--")) ||
       (p->valid?number(x,y,69,3,6,10,p->cal[3],2):ascii_text(x,y,69,3,6,10,"--")))return 2;
    if(glyph(x,y,31,3,10,10,0x5e74) || glyph(x,y,57,3,10,10,0x6708) || glyph(x,y,83,3,10,10,0x65e5) ||
       glyph(x,y,98,3,10,10,0x661f) || glyph(x,y,109,3,10,10,0x671f))return 1;
    if(p->valid && glyph(x,y,122,3,10,10,chinese_digit(week)))return week==0u || week==6u?2u:1u;
    return 0;
    }
    if(p->valid)return clock_time_pixel(p->seconds,x,y);
    if(y<31u || y>=74u || x<58u || x>=158u)return 0;
    return seven_segment(x,y,58,31,20,43,10) || seven_segment(x,y,82,31,20,43,10) ||
           seven_segment(x,y,114,31,20,43,10) || seven_segment(x,y,138,31,20,43,10) ||
           box(x,y,106,41,3,4) || box(x,y,106,61,3,4);
}
static unsigned calendar_pixel(const InkState *s,const PageContext *p,unsigned x,unsigned y) {
    unsigned weekday,column,row,cell,day,row_height,week;int left,top;unsigned ink;
    if(x==135u && y<87u)return 1;
    if(x<135u) {
        if(y>=2u && y<15u && x>=3u && x<133u) {
            column=(x-3u)/19u;weekday=(column+s->week_start)%7u;
            if(glyph(x,y,7+(int)column*19,3,10,10,chinese_digit(weekday)))return 0;
            return weekday==0u || weekday==6u?2u:1u;
        }
        if(!p->valid || y<16u || y>=86u || x<2u)return 0;
        row_height=70u/p->rows;column=(x-2u)/19u;row=(y-16u)/row_height;
        if(column>=7u || row>=p->rows)return 0;
        cell=row*7u+column;if(cell<p->first)return 0;day=cell-p->first+1u;
        if(day>p->cal[5])return 0;
        left=3+(int)column*19;top=16+(int)(row*row_height);
        weekday=(column+s->week_start)%7u;ink=weekday==0u || weekday==6u?2u:1u;
        if(day==p->cal[3]) {
            if(number(x,y,left+(day<10u?6:2),top+1,6,9,day,day<10u?1:2))return 0;
            return box(x,y,left,top,17,10)?2u:0u;
        }
        return number(x,y,left+(day<10u?6:2),top+1,6,9,day,day<10u?1:2)?ink:0u;
    }
    if(y<17u)return sensors_pixel(p,x,y);
    if((y==17u) || ((y==49u || y==70u) && x%4u<2u))return 1;
    if(seven_segment(x,y,157,23,17,23,p->valid?p->cal[3]/10u:10u) || seven_segment(x,y,178,23,17,23,p->valid?p->cal[3]%10u:10u))return 2;
    if(p->valid) {
        if(number(x,y,141,56,5,10,get16(p->cal),4) || number(x,y,p->cal[2]<10u?184:181,56,5,10,p->cal[2],p->cal[2]<10u?1:2))return 2;
        if(glyph(x,y,166,55,10,10,0x5e74) || glyph(x,y,195,55,10,10,0x6708))return 1;
        week=p->cal[4];
        if(glyph(x,y,154,75,10,10,0x661f) || glyph(x,y,165,75,10,10,0x671f))return 1;
        if(glyph(x,y,180,75,10,10,chinese_digit(week)))return week==0u || week==6u?2u:1u;
    }
    return 0;
}
static unsigned page_pixel(const InkState *s,const PageContext *p,unsigned x,unsigned y) {
    if(x==0u || x==211u || y==0u || y==103u)return 1;
    if(y>=87u)return footer_pixel(p,x,y);
    if(s->mode==2)return clock_pixel(p,x,y);
    if(s->mode==1)return calendar_pixel(s,p,x,y);
    if(y==17u)return 1;
    return ascii_text(x,y,8,4,5,10,"INK-TAG / STELLAR M3N") || ascii_text(x,y,8,30,5,10,"CC2640R2F  104 X 212") || ascii_text(x,y,8,48,5,10,"BLE READY") || ascii_text(x,y,8,65,5,10,p->id);
}
static void render_page(InkState *s) {
    PageContext p;unsigned row,column,bit,x,y,plane;uint8_t packed;uint32_t result;
    if(s->clock_partial_flags&CLOCK_FAULT)return;
    s->clock_partial_flags=0;s->clock_partial_count=0;
    if(s->mode==3) {GOLD_EPD_CLEAR(0xff);return;}
    zero_bytes(&p,sizeof(p));p.valid=(uint8_t)page_local_seconds(s,&p.seconds);
    if(p.valid)ink_calendar_fields(p.seconds,p.cal);
    sample_telemetry(&p.telemetry);result=*(volatile const uint16_t *)0x200008ccu;
    for(bit=0;bit<4;bit++)p.id[bit]="0123456789ABCDEF"[(result>>(12u-4u*bit))&15u];
    if(p.valid) {p.first=(uint8_t)((p.cal[4]+7u-(p.cal[3]-1u)%7u-s->week_start)%7u);p.rows=(uint8_t)((p.first+p.cal[5]+6u)/7u);}
    if(p.rows<5u)p.rows=5;
    s->last_render_key=p.valid?p.seconds/(s->mode==1?3600u:60u):0xfffffffeu;
    GOLD_EPD_INIT(s->color==1u?1u:2u);
    for(plane=0;plane<2u;plane++) {
        if(plane)GOLD_EPD_RED();else GOLD_EPD_BLACK();
        for(row=0;row<212u;row++) {
            for(column=0;column<13u;column++) {
                packed=plane?0u:0xffu;
                for(bit=0;bit<8u;bit++) {
                    inverse_coordinate(s,column*8u+bit,row,&x,&y);result=page_pixel(s,&p,x,y);
                    if(s->color==1u && result==2u)result=1u;
                    if(result==(plane?2u:1u))packed^=(uint8_t)(0x80u>>bit);
                }
                GOLD_EPD_BYTE(packed);
            }
            if((row&7u)==7u)ink_epd_delay(1);
        }
    }
    GOLD_EPD_DISPLAY();GOLD_EPD_INITIALIZED=0;
    if(s->mode==2u && p.valid && s->color==2u && s->transform==11u && !s->scale)
        s->clock_partial_flags=CLOCK_BASELINE;
}
#include "clock_partial.inc"
