/* SPDX-License-Identifier: AGPL-3.0-only
 * Small ASCII native pages. Pixel packing matches the legacy browser at the
 * default transform (11), corrected from the user's physical X-mirror test. There is no framebuffer and no flash persistence. */
static const uint8_t digit_columns[10][5]={
 {0x3e,0x51,0x49,0x45,0x3e},{0,0x42,0x7f,0x40,0},
 {0x42,0x61,0x51,0x49,0x46},{0x21,0x41,0x45,0x4b,0x31},
 {0x18,0x14,0x12,0x7f,0x10},{0x27,0x45,0x45,0x45,0x39},
 {0x3c,0x4a,0x49,0x49,0x30},{1,0x71,9,5,3},
 {0x36,0x49,0x49,0x49,0x36},{6,0x49,0x49,0x29,0x1e}
};
static const uint8_t letter_columns[26][5]={
 {0x7e,0x11,0x11,0x11,0x7e},{0x7f,0x49,0x49,0x49,0x36},
 {0x3e,0x41,0x41,0x41,0x22},{0x7f,0x41,0x41,0x22,0x1c},
 {0x7f,0x49,0x49,0x49,0x41},{0x7f,9,9,9,1},
 {0x3e,0x41,0x49,0x49,0x7a},{0x7f,8,8,8,0x7f},
 {0,0x41,0x7f,0x41,0},{0x20,0x40,0x41,0x3f,1},
 {0x7f,8,0x14,0x22,0x41},{0x7f,0x40,0x40,0x40,0x40},
 {0x7f,2,0x0c,2,0x7f},{0x7f,4,8,0x10,0x7f},
 {0x3e,0x41,0x41,0x41,0x3e},{0x7f,9,9,9,6},
 {0x3e,0x41,0x51,0x21,0x5e},{0x7f,9,0x19,0x29,0x46},
 {0x46,0x49,0x49,0x49,0x31},{1,1,0x7f,1,1},
 {0x3f,0x40,0x40,0x40,0x3f},{0x1f,0x20,0x40,0x20,0x1f},
 {0x3f,0x40,0x38,0x40,0x3f},{0x63,0x14,8,0x14,0x63},
 {7,8,0x70,8,7},{0x61,0x51,0x49,0x45,0x43}
};
typedef struct { unsigned year,month,day,weekday,days; uint32_t day_number; } Date;
static uint8_t glyph_column(char character,unsigned column) {
    if(column>=5) return 0;
    if(character>='0' && character<='9') return digit_columns[character-'0'][column];
    if(character>='A' && character<='Z') return letter_columns[character-'A'][column];
    if(character=='-') return 8;
    if(character==':') return column==2?0x36:0;
    if(character=='/') return (uint8_t)(0x20u>>column);
    return 0;
}
static unsigned string_length(const char *p) {unsigned n=0;while(p[n]) n++;return n;}
static int text_pixel(unsigned x,unsigned y,int left,int top,unsigned scale,const char *text) {
    unsigned dx,dy,column,index;
    if((int)x<left || (int)y<top || y>=(unsigned)(top+(int)(7u*scale))) return 0;
    dx=(x-(unsigned)left)/scale;dy=(y-(unsigned)top)/scale;
    index=dx/6u;column=dx%6u;
    if(index>=string_length(text)) return 0;
    return (glyph_column(text[index],column)>>dy)&1u;
}
static void two_digits(char *p,unsigned value) {p[0]=(char)('0'+value/10u%10u);p[1]=(char)('0'+value%10u);}
static unsigned leap_year(unsigned y) {return (!(y%4u) && (y%100u || !(y%400u)));}
static Date date_from_seconds(uint32_t seconds) {
    static const uint8_t days[12]={31,28,31,30,31,30,31,31,30,31,30,31};
    Date d;uint32_t rest=seconds/86400u;unsigned count;
    d.day_number=rest;d.weekday=(unsigned)((rest+4u)%7u);d.year=1970;
    for(;;) {count=leap_year(d.year)?366u:365u;if(rest<count) break;rest-=count;d.year++;}
    d.month=1;
    for(;;) {count=days[d.month-1]+((d.month==2)?leap_year(d.year):0u);if(rest<count) break;rest-=count;d.month++;}
    d.day=(unsigned)rest+1;d.days=count;return d;
}
static void inverse_coordinate(InkState *s,unsigned tx,unsigned ty,unsigned *x,unsigned *y) {
    if(s->transform&4u) tx=103u-tx;
    if(s->transform&8u) ty=211u-ty;
    switch(s->transform&3u) {
    case 1:*x=ty;*y=103u-tx;break;
    case 2:*x=103u-tx;*y=211u-ty;break;
    case 3:*x=211u-ty;*y=tx;break;
    default:*x=tx;*y=ty;break;
    }
}
static int page_pixel(InkState *s,const Date *date,unsigned x,unsigned y,unsigned width,const char *date_text,const char *time_text) {
    unsigned scale=width>150?5u:3u;
    int center=(int)(width-30u*scale)/2;
    if(y==17u || y==88u) return 1;
    if(text_pixel(x,y,(int)(width-48u)/2,4,1,"INK-TAG")) return 1;
    if(text_pixel(x,y,(int)(width-60u)/2,94,1,"CC2640R2F")) return 1;
    if(s->mode==0) {
        return text_pixel(x,y,4,28,1,"STELLAR M3N") ||
            text_pixel(x,y,4,44,1,"104 X 212") || text_pixel(x,y,4,60,1,"BLE READY");
    }
    if(s->mode==2) {
        return text_pixel(x,y,center,27,scale,time_text) ||
            text_pixel(x,y,(int)(width-60u)/2,76,1,date_text);
    }
    if(s->mode==1) {
        unsigned first=(date->weekday+7u-((date->day-1u)%7u)-s->week_start)%7u;
        unsigned cell_width=width/7u;
        unsigned grid_top=42u;
        unsigned column=x/cell_width,row=(y-grid_top)/7u;
        unsigned cell=row*7u+column;
        unsigned number=cell+1u-first;
        char day_text[3]={0,0,0};
        if(text_pixel(x,y,(int)(width-60u)/2,23,1,date_text)) return 1;
        if(y<grid_top || y>=grid_top+42u || column>=7u || cell<first || number>date->days) return 0;
        two_digits(day_text,number);if(number<10) day_text[0]=' ';
        return text_pixel(x,y,(int)(column*cell_width+(cell_width-12u)/2u),(int)(grid_top+row*7u),1,day_text);
    }
    return 0;
}
static void render_page(InkState *s) {
    uint32_t seconds=local_now(s);Date date=date_from_seconds(seconds);
    char date_text[11]="0000-00-00",time_text[6]="00:00";
    unsigned native_row,byte_column,bit,x,y,width=(s->transform&1u)?212u:104u;
    uint8_t packed;
    s->last_render_key=seconds/(s->mode==1?86400u:60u);
    if(s->mode==3) {GOLD_EPD_CLEAR(0xff);return;}
    date_text[0]=(char)('0'+date.year/1000u%10u);date_text[1]=(char)('0'+date.year/100u%10u);
    two_digits(date_text+2,date.year);two_digits(date_text+5,date.month);two_digits(date_text+8,date.day);
    two_digits(time_text,(unsigned)(seconds/3600u%24u));two_digits(time_text+3,(unsigned)(seconds/60u%60u));
    GOLD_EPD_INIT(1);GOLD_EPD_BLACK();
    for(native_row=0;native_row<212;native_row++) for(byte_column=0;byte_column<13;byte_column++) {
        packed=0xff;
        for(bit=0;bit<8;bit++) {
            inverse_coordinate(s,byte_column*8u+bit,native_row,&x,&y);
            if(page_pixel(s,&date,x,y,width,date_text,time_text)) packed&=(uint8_t)~(0x80u>>bit);
        }
        GOLD_EPD_BYTE(packed);
    }
    GOLD_EPD_RED();for(native_row=0;native_row<PLANE_BYTES;native_row++) GOLD_EPD_BYTE(0);
    GOLD_EPD_DISPLAY();GOLD_EPD_INITIALIZED=0;
}
