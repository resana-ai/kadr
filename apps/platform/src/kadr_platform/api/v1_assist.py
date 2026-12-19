from typing import Any, Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field

from kadr_platform.deps import Db, OrgHeader, Rt, UserCaller, org_scope
from kadr_platform.errors import ProblemError
from kadr_platform.models import User
from kadr_platform.services import assist

router = APIRouter(prefix="/platform/v1/ai", tags=["ai"])

Product = Literal["kadr", "pazira", "moaref", "fori", "ahanroba", "niroo", "core"]
Task = Literal["summarize", "classify", "suggest", "explain", "draft"]
Tone = Literal["neutral", "good", "warn", "risk"]
Source = Literal["model", "rules"]
SURFACE = r"^[a-z0-9_.-]+$"


class LabelIn(BaseModel):
    value: str = Field(min_length=1, max_length=40)
    description: str = Field(default="", max_length=200)


class AssistIn(BaseModel):
    product: Product
    surface: str = Field(min_length=1, max_length=64, pattern=SURFACE)
    task: Task
    locale: Literal["en", "fa"] = "en"
    title: str | None = Field(default=None, max_length=200)
    context: dict[str, Any]
    labels: list[LabelIn] | None = Field(default=None, min_length=2, max_length=12)
    instruction: str | None = Field(default=None, max_length=500)
    refresh: bool = False


class PointOut(BaseModel):
    text: str
    tone: Tone


class LabelOut(BaseModel):
    value: str
    confidence: float
    rationale: str


class ActionOut(BaseModel):
    label: str
    prompt: str


class AssistOut(BaseModel):
    task: Task
    headline: str
    points: list[PointOut]
    label: LabelOut | None
    actions: list[ActionOut]
    draft: str | None
    source: Source
    model: str | None
    cached: bool
    generated_at: str


class ItemIn(BaseModel):
    id: str = Field(min_length=1, max_length=64)
    text: str = Field(min_length=1, max_length=2000)


class ClassifyIn(BaseModel):
    product: Product
    surface: str = Field(min_length=1, max_length=64, pattern=SURFACE)
    locale: Literal["en", "fa"] = "en"
    labels: list[LabelIn] = Field(min_length=2, max_length=12)
    items: list[ItemIn] = Field(min_length=1, max_length=25)
    instruction: str | None = Field(default=None, max_length=500)
    refresh: bool = False


class ClassifiedOut(BaseModel):
    id: str
    label: str | None
    confidence: float
    rationale: str


class ClassifyOut(BaseModel):
    items: list[ClassifiedOut]
    source: Source
    model: str | None
    cached: bool


def _user(who: Any) -> User:
    if who.user is None:
        raise ProblemError(403, "forbidden", "the assistant answers a person")
    user: User = who.user
    return user


@router.post("/assist", response_model=AssistOut)
async def assist_page(
    body: AssistIn, who: UserCaller, session: Db, rt: Rt, org: OrgHeader = None
) -> dict[str, Any]:
    org_id = await org_scope(session, who, org)
    return await assist.respond(
        session,
        rt,
        user=_user(who),
        org_id=org_id,
        kind=assist.ASSIST,
        request=body.model_dump(),
    )


@router.post("/classify", response_model=ClassifyOut)
async def classify_items(
    body: ClassifyIn, who: UserCaller, session: Db, rt: Rt, org: OrgHeader = None
) -> dict[str, Any]:
    org_id = await org_scope(session, who, org)
    return await assist.respond(
        session,
        rt,
        user=_user(who),
        org_id=org_id,
        kind=assist.CLASSIFY,
        request=body.model_dump(),
    )
