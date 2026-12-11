CC ?= riscv64-linux-gnu-gcc
CFLAGS = -O2 -static -march=rv64gc -mabi=lp64d -fno-tree-vectorize

microbench: microbench.c
	$(CC) $(CFLAGS) -o $@ $<

clean:
	rm -f microbench
