#include <gtest/gtest.h>

#include "mem/cache/replacement_policies/reuse_aware_rp.hh"
#include "params/ReuseAwareRP.hh"

gem5::EventQueue reuseAwareEventQueue("ReuseAwareRPTest Queue");

class ReuseAwareRPTest : public ::testing::Test
{
  protected:
    std::shared_ptr<gem5::replacement_policy::ReuseAware> rp;
    std::vector<gem5::ReplaceableEntry> entries;
    gem5::ReplacementCandidates candidates;

    void SetUp() override
    {
        gem5::ReuseAwareRPParams params;
        params.eventq_index = 0;
        rp = std::make_shared<gem5::replacement_policy::ReuseAware>(params);
        gem5::curEventQueue(&reuseAwareEventQueue);
        entries.resize(3);
        for (auto &entry : entries) {
            entry.replacementData = rp->instantiateEntry();
            candidates.push_back(&entry);
        }
    }
};

TEST_F(ReuseAwareRPTest, InvalidEntriesHavePriority)
{
    for (auto &entry : entries)
        rp->reset(entry.replacementData);
    rp->invalidate(entries[2].replacementData);
    EXPECT_EQ(rp->getVictim(candidates), &entries[2]);
}

TEST_F(ReuseAwareRPTest, TouchRaisesReusePriority)
{
    for (auto &entry : entries)
        rp->reset(entry.replacementData);
    rp->touch(entries[0].replacementData);
    rp->touch(entries[0].replacementData);
    EXPECT_NE(rp->getVictim(candidates), &entries[0]);
}

TEST_F(ReuseAwareRPTest, EqualScoresAreDeterministic)
{
    for (auto &entry : entries)
        rp->reset(entry.replacementData);
    EXPECT_EQ(rp->getVictim(candidates), &entries[0]);
    EXPECT_EQ(rp->getVictim(candidates), &entries[0]);
}
