/* SPDX-License-Identifier: AGPL-3.0-only */
#define NFC_NDEF_MAX 192u
#define NFC_SESSION_IDLE_SECONDS 10u
#define NFC_COMMAND_MASK 0x1b1eu
typedef struct {
    uint32_t pin_state[3];
    uint8_t rx[212], tx[212], frame[32], last_frame[32];
    uint8_t ndef[NFC_NDEF_MAX], stage[NFC_NDEF_MAX], coverage[24];
    uint8_t original_rf[12], current_rf[12], energy[16];
    uint16_t rx_length, tx_length, tx_position, ndef_length;
    uint8_t started, ready, irq_armed, servicing, session_active, consumed, frame_payload, regulator;
    uint8_t app_selected, file, rx_block, tx_block, last_length, tx_busy;
    uint8_t write_active, configured, last_result, last_opcode, action, diagnostic;
    uint32_t last_sequence, high_sequence, action_time, action_sequence, activity;
} NfcState;
