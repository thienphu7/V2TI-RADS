"""The kind of follow-up exam an interval implies."""

from app.domain.lungrads.models import FollowUpType

# Longest interval, in days, read as each scheduled follow-up: half way to the next one. The ACR
# gives the schedule (1-3, 3, 6, 12 months) and no tolerance; physician to confirm.
_KIND_LIMITS = (
    (59, FollowUpType.FU_1_3M),
    (136, FollowUpType.FU_3M),
    (273, FollowUpType.FU_6M),
)


def follow_up_kind(days: int, after_category_0: bool = False) -> FollowUpType:
    """The scheduled follow-up an interval comes closest to.

    A repeat within 4.5 months of a category 0 is the 1-3 month one.
    """
    kind = next((k for limit, k in _KIND_LIMITS if days <= limit), FollowUpType.ANNUAL)
    if after_category_0 and kind is FollowUpType.FU_3M:
        return FollowUpType.FU_1_3M
    return kind
