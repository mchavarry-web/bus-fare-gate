"""Wallets — user & company virtual balances, topups, fare payments, daily settlement."""

import os
import uuid
from datetime import date as date_cls, datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.models import (
    Transaction,
    Wallet,
    WalletTransaction,
    WalletTxType,
    WalletType,
    Shift,
)
from app.schemas.schemas import (
    DailySettlementOut,
    TopupManual,
    TopupStripe,
    WalletCreate,
    WalletOut,
    WalletPayFare,
    WalletTxOut,
)

router = APIRouter(prefix="/wallets", tags=["wallets"])


async def _get_or_create_company_wallet(db: AsyncSession, org_id: str) -> Wallet:
    result = await db.execute(
        select(Wallet).where(
            Wallet.org_id == org_id,
            Wallet.wallet_type == WalletType.COMPANY,
        ).limit(1)
    )
    w = result.scalar_one_or_none()
    if w:
        return w
    w = Wallet(
        org_id=org_id,
        wallet_type=WalletType.COMPANY,
        label="Billetera empresa",
        balance_cents=0,
        currency="PEN",
        active=True,
    )
    db.add(w)
    await db.flush()
    return w


@router.get("", response_model=list[WalletOut])
async def list_wallets(
    wallet_type: str | None = None,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    q = select(Wallet).where(Wallet.org_id == user.org_id)
    if wallet_type:
        q = q.where(Wallet.wallet_type == WalletType(wallet_type))
    q = q.order_by(Wallet.created_at.desc())
    result = await db.execute(q)
    return result.scalars().all()


@router.post("", response_model=WalletOut, status_code=status.HTTP_201_CREATED)
async def create_wallet(
    body: WalletCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    try:
        wt = WalletType(body.wallet_type)
    except ValueError:
        raise HTTPException(400, "Invalid wallet_type")
    w = Wallet(
        org_id=user.org_id,
        wallet_type=wt,
        owner_user_id=body.owner_user_id,
        label=body.label,
        currency=body.currency,
        balance_cents=0,
        active=True,
    )
    db.add(w)
    await db.commit()
    await db.refresh(w)
    return w


@router.get("/settlement/daily", response_model=DailySettlementOut)
async def daily_settlement(
    date: str | None = Query(None, description="YYYY-MM-DD"),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    if date:
        try:
            target = datetime.strptime(date, "%Y-%m-%d").date()
        except ValueError:
            raise HTTPException(400, "Invalid date, expected YYYY-MM-DD")
    else:
        target = datetime.now(timezone.utc).date()

    start = datetime.combine(target, datetime.min.time(), tzinfo=timezone.utc)
    end = datetime.combine(target, datetime.max.time(), tzinfo=timezone.utc)

    # Total fare from wallet fare payments + cash/nfc transactions
    fare_wallet_q = select(func.coalesce(func.sum(WalletTransaction.amount_cents), 0)).where(
        WalletTransaction.org_id == user.org_id,
        WalletTransaction.tx_type == WalletTxType.FARE_PAYMENT,
        WalletTransaction.created_at >= start,
        WalletTransaction.created_at <= end,
    )
    # Note: fare payment stored as negative on user wallet. Use abs via sum of absolute value.
    # Simpler: sum company-credit fare payments only (positive).
    fare_wallet_total = await db.execute(
        select(func.coalesce(func.sum(WalletTransaction.amount_cents), 0)).where(
            WalletTransaction.org_id == user.org_id,
            WalletTransaction.tx_type == WalletTxType.FARE_PAYMENT,
            WalletTransaction.amount_cents > 0,
            WalletTransaction.created_at >= start,
            WalletTransaction.created_at <= end,
        )
    )
    fare_wallet_total = fare_wallet_total.scalar() or 0

    tx_total = await db.execute(
        select(
            func.coalesce(func.sum(Transaction.fare_amount_cents), 0),
            func.count(Transaction.id),
        ).where(
            Transaction.org_id == user.org_id,
            Transaction.timestamp >= start,
            Transaction.timestamp <= end,
        )
    )
    tx_sum, tx_count = tx_total.one()

    topup_total = await db.execute(
        select(func.coalesce(func.sum(WalletTransaction.amount_cents), 0)).where(
            WalletTransaction.org_id == user.org_id,
            WalletTransaction.tx_type.in_([WalletTxType.TOPUP_MANUAL, WalletTxType.TOPUP_STRIPE]),
            WalletTransaction.created_at >= start,
            WalletTransaction.created_at <= end,
        )
    )
    topup_total = topup_total.scalar() or 0

    shifts_count = await db.execute(
        select(func.count(Shift.id)).where(
            Shift.org_id == user.org_id,
            Shift.started_at >= start,
            Shift.started_at <= end,
        )
    )
    shifts_count = shifts_count.scalar() or 0

    company = await _get_or_create_company_wallet(db, user.org_id)
    await db.commit()

    total_fare = int(fare_wallet_total) + int(tx_sum or 0)
    # Pending transfer = company wallet balance that hasn't been settled yet
    pending = company.balance_cents

    return DailySettlementOut(
        date=target.isoformat(),
        total_fare_cents=total_fare,
        total_topup_cents=int(topup_total),
        company_wallet_balance_cents=company.balance_cents,
        pending_transfer_cents=pending,
        shifts_count=int(shifts_count),
        transactions_count=int(tx_count or 0),
    )


@router.post("/settlement/process", response_model=WalletTxOut)
async def process_settlement(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Mark current company wallet balance as settled (transferred out)."""
    company = await _get_or_create_company_wallet(db, user.org_id)
    if company.balance_cents <= 0:
        raise HTTPException(400, "Nothing to settle")

    amount = company.balance_cents
    company.balance_cents = 0
    wtx = WalletTransaction(
        wallet_id=company.id,
        org_id=user.org_id,
        tx_type=WalletTxType.SETTLEMENT,
        amount_cents=-amount,
        balance_after_cents=0,
        description=f"Liquidación diaria {datetime.now(timezone.utc).date().isoformat()}",
    )
    db.add(wtx)
    await db.commit()
    await db.refresh(wtx)
    return wtx


@router.get("/{wallet_id}", response_model=WalletOut)
async def get_wallet(
    wallet_id: str,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    w = await db.get(Wallet, wallet_id)
    if not w or w.org_id != user.org_id:
        raise HTTPException(404, "Wallet not found")
    return w


@router.get("/{wallet_id}/transactions", response_model=list[WalletTxOut])
async def list_wallet_tx(
    wallet_id: str,
    limit: int = 50,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    w = await db.get(Wallet, wallet_id)
    if not w or w.org_id != user.org_id:
        raise HTTPException(404, "Wallet not found")
    result = await db.execute(
        select(WalletTransaction)
        .where(WalletTransaction.wallet_id == wallet_id)
        .order_by(WalletTransaction.created_at.desc())
        .limit(limit)
    )
    return result.scalars().all()


@router.post("/{wallet_id}/topup/manual", response_model=WalletTxOut)
async def topup_manual(
    wallet_id: str,
    body: TopupManual,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    if body.amount_cents <= 0:
        raise HTTPException(400, "amount_cents must be positive")
    w = await db.get(Wallet, wallet_id)
    if not w or w.org_id != user.org_id:
        raise HTTPException(404, "Wallet not found")
    w.balance_cents += body.amount_cents
    wtx = WalletTransaction(
        wallet_id=w.id,
        org_id=user.org_id,
        tx_type=WalletTxType.TOPUP_MANUAL,
        amount_cents=body.amount_cents,
        balance_after_cents=w.balance_cents,
        description=body.description or "Recarga manual",
    )
    db.add(wtx)
    await db.commit()
    await db.refresh(wtx)
    return wtx


@router.post("/{wallet_id}/topup/stripe", response_model=WalletTxOut)
async def topup_stripe(
    wallet_id: str,
    body: TopupStripe,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    if body.amount_cents <= 0:
        raise HTTPException(400, "amount_cents must be positive")
    w = await db.get(Wallet, wallet_id)
    if not w or w.org_id != user.org_id:
        raise HTTPException(404, "Wallet not found")

    stripe_key = os.getenv("STRIPE_SECRET_KEY")
    if stripe_key:
        try:
            import stripe  # type: ignore
            stripe.api_key = stripe_key
            pi = stripe.PaymentIntent.retrieve(body.stripe_payment_intent_id)
            if pi.status != "succeeded":
                raise HTTPException(400, f"PaymentIntent not succeeded: {pi.status}")
            if pi.amount != body.amount_cents:
                raise HTTPException(400, "Amount mismatch with Stripe PaymentIntent")
        except HTTPException:
            raise
        except Exception as e:
            raise HTTPException(400, f"Stripe verification failed: {e}")

    # Idempotency: if this PI already recorded, return existing
    existing = await db.execute(
        select(WalletTransaction).where(
            WalletTransaction.stripe_payment_intent_id == body.stripe_payment_intent_id
        )
    )
    dup = existing.scalar_one_or_none()
    if dup:
        return dup

    w.balance_cents += body.amount_cents
    wtx = WalletTransaction(
        wallet_id=w.id,
        org_id=user.org_id,
        tx_type=WalletTxType.TOPUP_STRIPE,
        amount_cents=body.amount_cents,
        balance_after_cents=w.balance_cents,
        description="Recarga Stripe",
        stripe_payment_intent_id=body.stripe_payment_intent_id,
    )
    db.add(wtx)
    await db.commit()
    await db.refresh(wtx)
    return wtx


@router.post("/pay-fare", response_model=WalletTxOut)
async def pay_fare(
    body: WalletPayFare,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    if body.fare_cents <= 0:
        raise HTTPException(400, "fare_cents must be positive")

    w = await db.get(Wallet, body.wallet_id)
    if not w or w.org_id != user.org_id:
        raise HTTPException(404, "Wallet not found")
    if not w.active:
        raise HTTPException(400, "Wallet inactive")
    if w.balance_cents < body.fare_cents:
        raise HTTPException(402, "Insufficient funds")

    ref = str(uuid.uuid4())

    # Debit user wallet
    w.balance_cents -= body.fare_cents
    user_tx = WalletTransaction(
        wallet_id=w.id,
        org_id=user.org_id,
        tx_type=WalletTxType.FARE_PAYMENT,
        amount_cents=-body.fare_cents,
        balance_after_cents=w.balance_cents,
        description=body.description or "Pago de tarifa",
        reference_id=ref,
    )
    db.add(user_tx)

    # Credit company wallet
    company = await _get_or_create_company_wallet(db, user.org_id)
    company.balance_cents += body.fare_cents
    company_tx = WalletTransaction(
        wallet_id=company.id,
        org_id=user.org_id,
        tx_type=WalletTxType.FARE_PAYMENT,
        amount_cents=body.fare_cents,
        balance_after_cents=company.balance_cents,
        description=body.description or "Cobro de tarifa",
        reference_id=ref,
    )
    db.add(company_tx)

    # Update shift totals if provided
    if body.shift_id:
        shift = await db.get(Shift, body.shift_id)
        if shift and shift.org_id == user.org_id:
            shift.passenger_total += 1
            shift.revenue_cents += body.fare_cents

    await db.commit()
    await db.refresh(user_tx)
    return user_tx
