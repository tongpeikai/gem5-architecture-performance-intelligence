#include <gtest/gtest.h>

#include "mem/cache/cache_blk.hh"
#include "sim/eventq.hh"

gem5::EventQueue eventQueue("CacheBlkAttributionTest Queue");

class TestCacheBlk : public gem5::CacheBlk
{
  public:
    using gem5::CacheBlk::setValid;
    using gem5::CacheBlk::operator=;
};

class CacheBlkAttributionTest : public ::testing::Test
{
  protected:
    void SetUp() override
    {
        gem5::curEventQueue(&eventQueue);
        eventQueue.setCurTick(0);
    }
};

TEST_F(CacheBlkAttributionTest, PrefetchSourceAndReuseLifecycle)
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

TEST_F(CacheBlkAttributionTest, MovePreservesUnusedPrefetchState)
{
    TestCacheBlk source;
    TestCacheBlk target;
    source.setValid();
    source.setPrefetched(100);

    target.gem5::CacheBlk::operator=(std::move(source));

    EXPECT_TRUE(target.wasPrefetched());
    EXPECT_TRUE(target.wasPrefetchFilled());
    EXPECT_EQ(target.demandUseCount(), 0u);
    EXPECT_FALSE(source.isValid());
    EXPECT_FALSE(source.wasPrefetchFilled());
}

TEST_F(CacheBlkAttributionTest, MovePreservesDemandUsedPrefetchState)
{
    TestCacheBlk source;
    TestCacheBlk target;
    source.setValid();
    source.setPrefetched(100);
    source.recordDemandUse();
    source.clearPrefetched();

    target.gem5::CacheBlk::operator=(std::move(source));

    EXPECT_FALSE(target.wasPrefetched());
    EXPECT_TRUE(target.wasPrefetchFilled());
    EXPECT_EQ(target.demandUseCount(), 1u);
    EXPECT_FALSE(source.isValid());
    EXPECT_FALSE(source.wasPrefetchFilled());
}
