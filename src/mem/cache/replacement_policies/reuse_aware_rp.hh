#ifndef __MEM_CACHE_REPLACEMENT_POLICIES_REUSE_AWARE_RP_HH__
#define __MEM_CACHE_REPLACEMENT_POLICIES_REUSE_AWARE_RP_HH__

#include "mem/cache/replacement_policies/base.hh"

namespace gem5
{

struct ReuseAwareRPParams;

namespace replacement_policy
{

/** A small, local reuse predictor with prefetch-aware insertion priority. */
class ReuseAware : public Base
{
  protected:
    struct ReuseAwareReplData : ReplacementData
    {
        Tick lastTouchTick = 0;
        uint8_t reuseScore = 0;
    };

  public:
    using Params = ReuseAwareRPParams;
    ReuseAware(const Params &p);
    ~ReuseAware() = default;

    void invalidate(const std::shared_ptr<ReplacementData>& replacement_data)
        override;
    void touch(const std::shared_ptr<ReplacementData>& replacement_data,
        const PacketPtr pkt) override;
    void touch(const std::shared_ptr<ReplacementData>& replacement_data) const
        override;
    void reset(const std::shared_ptr<ReplacementData>& replacement_data,
        const PacketPtr pkt) override;
    void reset(const std::shared_ptr<ReplacementData>& replacement_data) const
        override;
    ReplaceableEntry* getVictim(
        const ReplacementCandidates& candidates) const override;
    std::shared_ptr<ReplacementData> instantiateEntry() override;
};

} // namespace replacement_policy
} // namespace gem5

#endif
