#include <stdint.h>
#include <stdlib.h>

#define N (1u << 16)
#define ITERS (1u << 20)

static volatile uint64_t sink;
static uint32_t state = 1;
static uint32_t next_rand(void)
{
    state = state * 1664525u + 1013904223u;
    return state;
}

static void memory_mode(int mode)
{
    static uint64_t data[N];
    for (uint32_t i = 0; i < ITERS; ++i) {
        uint32_t index;
        switch (mode) {
        case 0: index = i & (N - 1); break;              /* sequential */
        case 1: index = (i * 16) & (N - 1); break;      /* stride */
        case 2: index = next_rand() & 1023; break;      /* hotset */
        case 3: index = next_rand() & (N - 1); break;   /* random */
        default:
            index = (i & 1) ? (next_rand() & 1023) : ((i * 32) & (N - 1));
            break;                                      /* hot + stream */
        }
        data[index] += (uint64_t)index + i;
        sink ^= data[index];
    }
}

static void compute_mode(void)
{
    uint64_t a = 1, b = 3, c = 7;
    for (uint32_t i = 0; i < ITERS; ++i) {
        a = a * 1664525u + b;
        b = b * 1103515245u + c;
        c ^= (a << 7) + (b >> 3);
    }
    sink = a ^ b ^ c;
}

static void branch_mode(void)
{
    uint64_t result = 0;
    for (uint32_t i = 0; i < ITERS; ++i) {
        uint32_t r = next_rand();
        if (r & 1) result += r;
        else if (r & 2) result ^= r;
        else result -= r;
    }
    sink = result;
}

static void dependency_mode(void)
{
    uint64_t value = 1;
    for (uint32_t i = 0; i < ITERS; ++i)
        value = (value * 6364136223846793005ull) + i;
    sink = value;
}

int main(int argc, char **argv)
{
    int mode = argc > 1 ? atoi(argv[1]) : 0;
    if (mode >= 0 && mode <= 4) memory_mode(mode);
    else if (mode == 5 || mode == 6) compute_mode();
    else if (mode == 7) branch_mode();
    else dependency_mode();
    return sink == UINT64_MAX;
}
