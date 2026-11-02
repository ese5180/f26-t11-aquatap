#ifndef AQUATAP_BOARD_IO_H
#define AQUATAP_BOARD_IO_H

#include <stdbool.h>
#include <stdint.h>

int board_io_init(void);
/* Call frequently. Reports one event per debounced BUTTON1 press. */
int board_io_poll(int64_t now_ms, bool *button_pressed);

#endif
