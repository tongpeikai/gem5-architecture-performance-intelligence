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

TEST(CacheBlkAttributionTest, MovePreservesUnusedPrefetchState)
{
    gem5::CacheBlk source;
    gem5::CacheBlk target;
    source.setValid();
    source.setPrefetched(100);

    target = std::move(source);

    EXPECT_TRUE(target.wasPrefetched());
    EXPECT_TRUE(target.wasPrefetchFilled());
    EXPECT_EQ(target.demandUseCount(), 0u);
    EXPECT_FALSE(source.isValid());
    EXPECT_FALSE(source.wasPrefetchFilled());
}

TEST(CacheBlkAttributionTest, MovePreservesDemandUsedPrefetchState)
{
    gem5::CacheBlk source;
    gem5::CacheBlk target;
    source.setValid();
    source.setPrefetched(100);
    source.recordDemandUse();
    source.clearPrefetched();

    target = std::move(source);

    EXPECT_FALSE(target.wasPrefetched());
    EXPECT_TRUE(target.wasPrefetchFilled());
    EXPECT_EQ(target.demandUseCount(), 1u);
    EXPECT_FALSE(source.isValid());
    EXPECT_FALSE(source.wasPrefetchFilled());
}
