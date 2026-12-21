/* SPDX-License-Identifier: AGPL-3.0-only */
#ifndef GOLDEN_ABI_H
#define GOLDEN_ABI_H
#include <stdint.h>
#include <stddef.h>

typedef struct { uint8_t len; const uint8_t *uuid; } AttrType;
typedef struct { AttrType type; uint8_t permissions; uint16_t handle; uint8_t *value; } Attr;
typedef struct { uint16_t connection; uint8_t value; } CharCfg;
typedef uint8_t (*ReadCallback)(uint16_t, Attr *, uint8_t *, uint16_t *, uint16_t, uint16_t, uint8_t);
typedef uint8_t (*WriteCallback)(uint16_t, Attr *, uint8_t *, uint16_t, uint16_t, uint8_t);
typedef struct { ReadCallback read; WriteCallback write; void *authorize; } ServiceCallbacks;
typedef char attr_size_must_be_16[(sizeof(Attr)==16) ? 1 : -1];
typedef char attr_value_must_be_at_12[(offsetof(Attr,value)==12) ? 1 : -1];
typedef char cfg_size_must_be_4[(sizeof(CharCfg)==4) ? 1 : -1];

#define FN(address, signature) ((signature)((address) | 1u))
#define GOLD_ADD_SERVICE FN(0xb5d4u, uint8_t (*)(uint32_t))
#define GOLD_MALLOC FN(0x740eu, void *(*)(uint32_t))
#define GOLD_FREE FN(0x7410u, void (*)(void *))
/* Original heapmgr statistics: total bytes, free bytes, largest allocation. */
#define GOLD_HEAP_STATS FN(0x7412u, void (*)(uint32_t *))
extern uint32_t ink_irq_lock(void);
extern void ink_irq_unlock(uint32_t key);
#define GOLD_DIRECT FN(0x776eu, uint32_t (*)(uint8_t, uint32_t, ...))
#define GOLD_CFG_INIT FN(0xb9fcu, void (*)(uint16_t, CharCfg *))
#define GOLD_CFG_WRITE FN(0xbaf6u, uint8_t (*)(uint16_t, Attr *, uint8_t *, uint16_t, uint16_t, uint16_t))
#define GOLD_CFG_READ FN(0xbb42u, uint16_t (*)(uint16_t, CharCfg *))
#define GOLD_CFG_NOTIFY FN(0xba30u, uint8_t (*)(CharCfg *, uint8_t *, uint8_t, Attr *, uint16_t, uint8_t, ReadCallback))
#define GOLD_SERIAL_NOTIFY FN(0xb624u, uint8_t (*)(uint8_t, uint8_t, void *))
#define GOLD_ENQUEUE FN(0xb188u, void (*)(uint8_t, uint8_t *, uint16_t))
#define GOLD_EVENT_POST FN(0x6260u, void (*)(void *, uint32_t))
#define GOLD_EVENT_PEND FN(0x6258u, uint32_t (*)(void *, uint32_t, uint32_t, uint32_t))
#define GOLD_GAP_SET FN(0x6270u, uint8_t (*)(uint16_t, uint8_t, const void *))
#define GOLD_GGS_SET FN(0xc91cu, uint8_t (*)(uint8_t, uint8_t, const void *))
#define GOLD_PIN_OPEN FN(0x90deu, void *(*)(void *, const uint32_t *))
#define GOLD_PIN_WRITE FN(0x9260u, uint32_t (*)(void *, uint8_t, uint32_t))
#define GOLD_PIN_READ FN(0x9226u, uint32_t (*)(uint8_t))
#define GOLD_PIN_IRQ FN(0x9296u, uint32_t (*)(void *, uint32_t))
#define GOLD_PIN_CALLBACK FN(0x92c6u, uint32_t (*)(void *, void (*)(void *, uint8_t)))
#define GOLD_TASK_SLEEP FN(0xbc2cu, void (*)(uint32_t))
#define GOLD_TICK_US (*(const uint32_t *)0x16b60u)
#define GOLD_GPIO_WRITE FN(0xbc34u, void (*)(uint32_t, uint32_t))
#define GOLD_GPIO_HANDLE (*(void *volatile *)0x200007a0u)
#define FACTORY_BLE_ADDRESS ((volatile const uint8_t *)0x500012e8u)
#define GOLD_EPD_INIT FN(0xbf3cu, void (*)(uint8_t))
#define GOLD_EPD_BLACK FN(0xbe3eu, void (*)(void))
#define GOLD_EPD_RED FN(0xbe64u, void (*)(void))
#define GOLD_EPD_WRITE FN(0xbe8au, void (*)(const uint8_t *, int))
#define GOLD_EPD_BYTE FN(0xbcc2u, void (*)(uint8_t))
#define GOLD_EPD_COMMAND FN(0xbcbau, void (*)(uint8_t))
#define GOLD_EPD_DISPLAY FN(0xbf30u, void (*)(void))
#define GOLD_EPD_SLEEP FN(0xbec2u, void (*)(void))
#define GOLD_EPD_CLEAR FN(0xbf00u, void (*)(uint8_t))
#define GOLD_NUM_CONNECTIONS (*(volatile const uint8_t *)0x20004f69u)
#define GOLD_EPD_EVENT (*(void *volatile *)0x200009d8u)
#define GOLD_EPD_INITIALIZED (*(volatile uint8_t *)0x200009d2u)
#define RTC_SECONDS (*(volatile const uint32_t *)0x40092008u)
/* The original callback accepts at most 251 bytes into the 256-byte receive
 * array at 0x200020d4. Bytes 252..255 are unreachable through FFF1. */
#define INK_STATE_SLOT (*(struct InkState *volatile *)0x200021d0u)
#endif
