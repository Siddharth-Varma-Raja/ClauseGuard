"""
Admin: review tenant topic corrections and retrain the clause classifier
=======================================================================
GET   /api/admin/corrections?status=pending      corrections waiting for a decision (topic and/or suggested risk)
PATCH /api/admin/corrections/{id}                approve, reject, or undo (status "pending")
GET   /api/admin/model                           the current model
GET   /api/admin/model/versions                  every saved version
POST  /api/admin/retrain                         queue a retrain; the retraining job trains a new version (a draft)
GET   /api/admin/retrain/latest                  the most recent run, for the progress page
POST  /api/admin/retrain/{id}/deploy             make a finished run's model the current one

Admins only (role "admin"). Nothing here trains a model or writes a model file: the retraining job does that.
Nothing here changes what tenants see until deploy, which only updates the current_model row.
"""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin
from app.database import get_db
from app.api.feedback_router import model_risk_of
from app.models.retrain import TrainingRun
from app.models.review import ClauseReview
from app.models.topic_correction import TopicCorrection
from app.models.user import User
from app.schemas.translation import CamelBaseModel, RiskChoice
from app.services.analysis import retrain_service as rs

router = APIRouter(prefix="/admin", tags=["Admin"])


class ReviewCorrectionOut(CamelBaseModel):
    id: str
    clause_text: str
    model_topic: str | None = None
    user_topic: str | None = None           # None when the tenant only suggested a different risk level
    model_risk: RiskChoice | None = None    # the clause's current level; None if the clause is gone
    suggested_risk: RiskChoice | None = None
    note: str | None = None
    status: Literal["pending", "approved", "rejected"]
    created_at: str


class CorrectionDecision(CamelBaseModel):
    status: Literal["pending", "approved", "rejected"]


class ModelSummaryOut(CamelBaseModel):
    version: str
    macro_f1: float | None = None      # empty until a retrain has scored the current model
    live_since: str | None = None
    approved_since_retrain: int
    waiting: int


class ModelVersionOut(CamelBaseModel):
    version: str
    created_at: str
    corrections_added: int
    macro_f1: float | None = None
    result: Literal["live", "draft", "kept", "replaced", "running", "failed"]


class RetrainRunOut(CamelBaseModel):
    id: str
    status: Literal["running", "finished", "failed"]
    step: Literal["adding", "training", "testing", "comparing"]
    started_at: str
    from_version: str
    to_version: str
    corrections_added: int
    old_score: float
    new_score: float | None = None
    deployed: bool = False
    leases_tested: int | None = None
    leases_total: int | None = None
    error: str | None = None


def _correction(c: TopicCorrection, model_risk: str | None) -> ReviewCorrectionOut:
    return ReviewCorrectionOut(
        id=c.id, clause_text=c.clause_text, model_topic=c.model_topic, user_topic=c.user_topic,
        model_risk=model_risk, suggested_risk=c.suggested_risk,
        note=c.note, status=c.status, created_at=c.created_at.isoformat(),
    )


async def _run(db: AsyncSession, r: TrainingRun) -> RetrainRunOut:
    """The job's statuses (queued, running, succeeded, failed) become the ones the admin pages know."""
    status_out = {"queued": "running", "running": "running", "succeeded": "finished", "failed": "failed"}[r.status]
    return RetrainRunOut(
        id=r.id, status=status_out, step=r.step, started_at=(r.started_at or r.created_at).isoformat(),
        from_version=r.from_version, to_version=r.to_version, corrections_added=r.corrections_added,
        old_score=r.old_score, new_score=r.new_score, deployed=await rs.is_deployed(db, r),
        leases_tested=r.leases_tested, leases_total=r.leases_total, error=r.error,
    )


# ── corrections ─────────────────────────────────────────────────────────────

@router.get("/corrections", response_model=list[ReviewCorrectionOut])
async def list_corrections(
    status_filter: Literal["pending", "approved", "rejected"] | None = Query(default=None, alias="status"),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> list[ReviewCorrectionOut]:
    q = (select(TopicCorrection, ClauseReview.risk_level)
         .outerjoin(ClauseReview, ClauseReview.id == TopicCorrection.clause_review_id)
         .order_by(TopicCorrection.created_at))
    if status_filter:
        q = q.where(TopicCorrection.status == status_filter)
    return [_correction(c, model_risk_of(level) if level is not None else None)
            for c, level in (await db.execute(q)).all()]


@router.patch("/corrections/{correction_id}", response_model=ReviewCorrectionOut)
async def decide_correction(
    correction_id: str,
    body: CorrectionDecision,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> ReviewCorrectionOut:
    c = await db.get(TopicCorrection, correction_id)
    if c is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Correction not found.")
    if c.used_in_version and body.status != "approved":
        raise HTTPException(status.HTTP_409_CONFLICT, detail=f"This correction is already part of {c.used_in_version}, so it can no longer be changed.")
    c.status = body.status
    await db.commit()
    clause = await db.get(ClauseReview, c.clause_review_id) if c.clause_review_id else None
    return _correction(c, model_risk_of(clause.risk_level) if clause else None)


# ── model ───────────────────────────────────────────────────────────────────

@router.get("/model", response_model=ModelSummaryOut)
async def get_model(admin: User = Depends(require_admin), db: AsyncSession = Depends(get_db)) -> ModelSummaryOut:
    info = await rs.current_info(db)
    if info is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="No trained model is live yet.")
    waiting = (await db.execute(
        select(func.count()).select_from(TopicCorrection).where(TopicCorrection.status == "pending")
    )).scalar_one()
    return ModelSummaryOut(
        version=info["version"], macro_f1=info["score"],
        live_since=info["since"].isoformat() if info["since"] else None,
        approved_since_retrain=await rs.count_approved_unused(db), waiting=waiting,
    )


@router.get("/model/versions", response_model=list[ModelVersionOut])
async def list_versions(admin: User = Depends(require_admin), db: AsyncSession = Depends(get_db)) -> list[ModelVersionOut]:
    versions = sorted(await rs.list_versions(db), key=lambda v: (v["created_at"] is not None, v["created_at"] or 0))
    return [ModelVersionOut(version=v["version"], created_at=(v["created_at"].isoformat() if v["created_at"] else ""),
                            corrections_added=v["corrections_added"], macro_f1=v["macro_f1"], result=v["result"])
            for v in versions]


# ── retrain ─────────────────────────────────────────────────────────────────

@router.post("/retrain", response_model=RetrainRunOut, status_code=status.HTTP_202_ACCEPTED)
async def start_retrain(admin: User = Depends(require_admin), db: AsyncSession = Depends(get_db)) -> RetrainRunOut:
    try:
        return await _run(db, await rs.start_run(db, admin.id))
    except rs.SetupError as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    except rs.JobStartError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, detail=str(exc))


@router.get("/retrain/latest", response_model=RetrainRunOut | None)
async def latest_retrain(admin: User = Depends(require_admin), db: AsyncSession = Depends(get_db)) -> RetrainRunOut | None:
    await rs.active_run(db)            # closes a run that got stuck, so the page does not wait for it forever
    run = await rs.latest_run(db)
    return await _run(db, run) if run else None


@router.post("/retrain/{run_id}/deploy", response_model=RetrainRunOut)
async def deploy_retrain(run_id: str, admin: User = Depends(require_admin), db: AsyncSession = Depends(get_db)) -> RetrainRunOut:
    run = await db.get(TrainingRun, run_id)
    if run is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Retrain not found.")
    try:
        return await _run(db, await rs.deploy_run(db, run, admin.id))
    except ValueError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, detail=str(exc))
