from pydantic import ValidationError

from kadr_api.context import Ctx
from kadr_api.errors import ProblemError
from kadr_common.platform import Entitlements, PlatformError


async def checked_plan(ctx: Ctx, key: str) -> Entitlements:
    try:
        contract = await ctx.platform.entitlements(ctx.tenant)
    except (PlatformError, TimeoutError, ValidationError) as exc:
        raise ProblemError(
            503, "platform-unavailable", "Could not verify the current plan. Try again."
        ) from exc
    if key not in contract.limits or not contract.plan:
        raise ProblemError(
            503, "platform-unavailable", "Your plan does not specify this allowance."
        )
    return contract
