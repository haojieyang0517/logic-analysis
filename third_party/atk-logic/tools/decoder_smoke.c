#include <stdio.h>

#include "atk_decoder.h"

int main(int argc, char **argv)
{
    const atk_GSList *item;
    struct atk_decoder *sx1272;
    int count = 0;
    int result;

    if (argc != 2) {
        fprintf(stderr, "usage: decoder_smoke <runtime-dir>\n");
        return 2;
    }

    atk_log_loglevel_set(ATK_LOG_WARN);
    result = atk_decoder_init(argv[1]);
    if (result != ATK_OK) {
        fprintf(stderr, "atk_decoder_init=%d\n", result);
        return 3;
    }
    result = atk_decoder_load_all();
    if (result != ATK_OK) {
        fprintf(stderr, "atk_decoder_load_all=%d\n", result);
        atk_decoder_exit();
        return 4;
    }

    for (item = atk_decoder_list(); item; item = item->next)
        ++count;
    sx1272 = atk_decoder_get_by_id("sx1272");
    if (!sx1272) {
        fprintf(stderr, "sx1272 decoder not found; total=%d\n", count);
        atk_decoder_exit();
        return 5;
    }

    printf("decoder_runtime_ok total=%d id=%s name=%s\n",
           count, sx1272->id, sx1272->name);
    atk_decoder_exit();
    return 0;
}
