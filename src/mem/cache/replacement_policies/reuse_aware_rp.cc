#include "mem/cache/replacement_policies/reuse_aware_rp.hh"

#include <cassert>
#include <memory>

#include "params/ReuseAwareRP.hh"
#include "sim/cur_tick.hh"

namespace gem5
{

namespace replacement_policy
{

ReuseAware::ReuseAware(const Params &p) : Base(p) {}

void
ReuseAware::invalidate(const std::shared_ptr<ReplacementData>& replacement_data)
{
    assert(replacement_data);
    auto data = std::static_pointer_cast<ReuseAwareReplData>(replacement_data);
    data->lastTouchTick = 0;
    data->reuseScore = 0;
}

void
ReuseAware::touch(const std::shared_ptr<ReplacementData>& replacement_data,
    const PacketPtr pkt)
{
    assert(replacement_data);
    auto data = std::static_pointer_cast<ReuseAwareReplData>(replacement_data);
    if (data->reuseScore < 3)
        ++data->reuseScore;
    data->lastTouchTick = curTick();
}

void
ReuseAware::touch(const std::shared_ptr<ReplacementData>& replacement_data) const
{
    assert(replacement_data);
    auto data = std::static_pointer_cast<ReuseAwareReplData>(replacement_data);
    if (data->reuseScore < 3)
        ++data->reuseScore;
    data->lastTouchTick = curTick();
}

void
ReuseAware::reset(const std::shared_ptr<ReplacementData>& replacement_data,
    const PacketPtr pkt)
{
    assert(replacement_data);
    auto data = std::static_pointer_cast<ReuseAwareReplData>(replacement_data);
    data->reuseScore = (pkt && pkt->req && pkt->req->isPrefetch()) ? 0 : 1;
    data->lastTouchTick = curTick();
}

void
ReuseAware::reset(const std::shared_ptr<ReplacementData>& replacement_data) const
{
    assert(replacement_data);
    auto data = std::static_pointer_cast<ReuseAwareReplData>(replacement_data);
    data->reuseScore = 1;
    data->lastTouchTick = curTick();
}

ReplaceableEntry*
ReuseAware::getVictim(const ReplacementCandidates& candidates) const
{
    assert(!candidates.empty());
    ReplaceableEntry* victim = candidates.front();
    for (auto *candidate : candidates) {
        auto current = std::static_pointer_cast<ReuseAwareReplData>(
            candidate->replacementData);
        auto selected = std::static_pointer_cast<ReuseAwareReplData>(
            victim->replacementData);
        if (current->reuseScore < selected->reuseScore ||
            (current->reuseScore == selected->reuseScore &&
             current->lastTouchTick < selected->lastTouchTick)) {
            victim = candidate;
        }
    }
    return victim;
}

std::shared_ptr<ReplacementData>
ReuseAware::instantiateEntry()
{
    return std::make_shared<ReuseAwareReplData>();
}

} // namespace replacement_policy
} // namespace gem5
