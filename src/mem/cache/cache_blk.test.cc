#include <gtest/gtest.h>

#include "mem/cache/cache_blk.hh"

TEST(CacheBlkAttributionTest, PrefetchSourceAndReuseLifecycle)
{
    gem5::CacheBlk block;
    block.setPrefetched(100);
    EXPECT_TRUE(block.wasPrefetched());
    EXPECT_TRUE(block.wasPrefetchFilled());
    EXPECT_EQ(block.demandUseCount(), 0u);

    block.recordDemandUse();
    block.clearPrefetched();
    EXPECT_FALSE(block.wasPrefetched());
    EXPECT_TRUE(block.wasPrefetchFilled());
    EXPECT_EQ(block.demandUseCount(), 1u);

    block.invalidate();
    EXPECT_FALSE(block.wasPrefetchFilled());
    EXPECT_EQ(block.demandUseCount(), 0u);
}
