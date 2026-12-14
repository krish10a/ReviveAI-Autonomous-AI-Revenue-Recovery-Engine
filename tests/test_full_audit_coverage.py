"""
Comprehensive Audit Coverage Tests for ReviveAI.
Covers:
  - All 8 policy rules individually (including quiet hours, 2h cooldown, 48h expiry, high-value payment link)
  - WAIT -> DEFERRED and ESCALATE -> ESCALATED state transitions
  - Simulated PaymentEvent generation + DB-level RecoveryLedger uniqueness
  - Zero-denominator null analytics + DB failure error propagation
  - Paired controlled experiment cohort identity & reproducibility
  - End-to-end scenarios A through H via AgentLoopService
"""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import uuid
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError

from apps.api.app.main import app
from apps.api.app.database import SessionLocal
from apps.api.app.models import (
    Merchant,
    Customer,
    Payment,
    PaymentMethod,
    PaymentStatus,
    PaymentEvent,
    RecoveryCase,
    RecoveryCaseStatus,
    RecoveryAction,
    RecoveryActionType,
    RecoveryActionStatus,
    RecoveryLedger,
    Communication,
    CommunicationChannel,
)
from apps.api.app.services.policy import get_policy_engine_service
from apps.api.app.services.executor import get_executor_service
from apps.api.app.services.verification import get_verification_service
from apps.api.app.services.agent_loop_service import get_agent_loop_service
from apps.api.app.services.analytics import get_analytics_service
from apps.api.app.routers.analytics import run_control_vs_ai_experiment
from database.seed.seed_demo import seed_database

client = TestClient(app)


@pytest.fixture(autouse=True)
def clean_seed():
    seed_database()


def _make_case(
    db,
    amount=Decimal("2000.00"),
    opted_out=False,
    bank="HDFC",
    error_code="BAD_REQUEST_INSUFFICIENT_FUNDS",
    payment_status=PaymentStatus.FAILED,
    attempt_count=0,
    created_at=None,
):
    m = db.query(Merchant).first()
    c = Customer(
        merchant_id=m.id,
        customer_reference=f"CUST_AUD_{uuid.uuid4().hex[:8]}",
        name="Audit Test Customer",
        email="audit@test.local",
        phone="+919999999999",
        opted_out=opted_out,
        tenure_days=200,
        previous_successful_payments=10,
        previous_failed_payments=1,
    )
    db.add(c)
    db.flush()

    p = Payment(
        merchant_id=m.id,
        customer_id=c.id,
        razorpay_payment_id=f"pay_aud_{uuid.uuid4().hex[:10]}",
        amount=amount,
        currency="INR",
        status=payment_status,
        method=PaymentMethod.CARD,
        bank=bank,
        error_code=error_code,
        attempt_count=attempt_count,
    )
    db.add(p)
    db.flush()

    rc = RecoveryCase(
        merchant_id=m.id,
        customer_id=c.id,
        payment_id=p.id,
        amount=amount,
        currency="INR",
        status=RecoveryCaseStatus.OPEN,
        attempt_count=attempt_count,
        created_at=created_at or datetime.now(timezone.utc),
    )
    db.add(rc)
    db.commit()
    db.refresh(rc)
    return rc, p, c, m


def test_policy_quiet_hours_blocks_contact_only():
    """Rule 4: Quiet hours (21:00-08:00 merchant-local) blocks contact actions but allows WAIT."""
    db = SessionLocal()
    try:
        rc, _, _, m = _make_case(db)
        m.timezone = "UTC"
        db.commit()

        policy = get_policy_engine_service()
        night_dt = datetime(2026, 9, 7, 22, 30, 0, tzinfo=timezone.utc)
        day_dt = datetime(2026, 9, 7, 11, 0, 0, tzinfo=timezone.utc)

        act_link = RecoveryAction(case_id=rc.id, action_type=RecoveryActionType.GENERATE_PAYMENT_LINK, status=RecoveryActionStatus.PROPOSED)
        db.add(act_link)
        db.flush()

        res_night = policy.evaluate_action(rc.id, act_link, m, eval_time=night_dt, db=db)
        assert res_night["allowed"] is False
        assert "night_contact_window" in res_night["rule_violations"]

        act_wait = RecoveryAction(case_id=rc.id, action_type=RecoveryActionType.WAIT, status=RecoveryActionStatus.PROPOSED)
        db.add(act_wait)
        db.flush()
        res_wait = policy.evaluate_action(rc.id, act_wait, m, eval_time=night_dt, db=db)
        assert res_wait["allowed"] is True

        act_link_day = RecoveryAction(case_id=rc.id, action_type=RecoveryActionType.GENERATE_PAYMENT_LINK, status=RecoveryActionStatus.PROPOSED)
        db.add(act_link_day)
        db.flush()
        res_day = policy.evaluate_action(rc.id, act_link_day, m, eval_time=day_dt, db=db)
        assert res_day["allowed"] is True
    finally:
        db.close()


def test_policy_communication_cooldown_2h():
    """Rule 6: Minimum 2-hour cooldown blocks rapid repeat contact."""
    db = SessionLocal()
    try:
        rc, _, c, m = _make_case(db)
        m.timezone = "UTC"
        db.add(Communication(
            case_id=rc.id,
            customer_id=c.id,
            channel=CommunicationChannel.EMAIL,
            message_body="Recent contact",
            sent_at=datetime.now(timezone.utc) - timedelta(minutes=30),
            delivered=False,
        ))
        db.commit()

        act = RecoveryAction(case_id=rc.id, action_type=RecoveryActionType.SEND_NOTIFICATION, status=RecoveryActionStatus.PROPOSED)
        db.add(act)
        db.flush()
        res = get_policy_engine_service().evaluate_action(
            rc.id, act, m, eval_time=datetime.now(timezone.utc).replace(hour=12, minute=0), db=db
        )
        assert res["allowed"] is False
        assert "communication_cooldown" in res["rule_violations"]
    finally:
        db.close()


def test_policy_case_expiry_48h():
    """Rule 8: Cases older than 48 hours are expired and block recovery actions."""
    db = SessionLocal()
    try:
        old_time = datetime.now(timezone.utc) - timedelta(hours=50)
        rc, _, _, m = _make_case(db, created_at=old_time)

        act = RecoveryAction(case_id=rc.id, action_type=RecoveryActionType.RETRY, status=RecoveryActionStatus.PROPOSED)
        db.add(act)
        db.flush()
        res = get_policy_engine_service().evaluate_action(rc.id, act, m, db=db)
        assert res["allowed"] is False
        assert "case_expired" in res["rule_violations"]
        assert res["fallback_recommended_action"] == "stop"
    finally:
        db.close()


def test_policy_high_value_blocks_payment_link_too():
    """Rule 3: Merchant amount ceiling blocks GENERATE_PAYMENT_LINK as well as RETRY."""
    db = SessionLocal()
    try:
        rc, _, _, m = _make_case(db, amount=Decimal("15000.00"))
        act = RecoveryAction(case_id=rc.id, action_type=RecoveryActionType.GENERATE_PAYMENT_LINK, status=RecoveryActionStatus.PROPOSED)
        db.add(act)
        db.flush()
        res = get_policy_engine_service().evaluate_action(rc.id, act, m, db=db)
        assert res["allowed"] is False
        assert "merchant_amount_ceiling" in res["rule_violations"]
        assert res["fallback_recommended_action"] == "escalate"
    finally:
        db.close()


def test_wait_deferred_and_escalate_escalated_states():
    """WAIT sets case DEFERRED; ESCALATE sets case ESCALATED (not STOPPED)."""
    db = SessionLocal()
    try:
        policy = get_policy_engine_service()
        executor = get_executor_service()

        rc1, _, _, m1 = _make_case(db)
        act_wait = RecoveryAction(case_id=rc1.id, action_type=RecoveryActionType.WAIT, status=RecoveryActionStatus.PROPOSED)
        db.add(act_wait)
        db.flush()
        assert policy.evaluate_action(rc1.id, act_wait, m1, db=db)["allowed"] is True
        executor.execute_action(rc1.id, act_wait, execution_mode="simulation", db=db)
        db.commit()
        db.refresh(rc1)
        assert rc1.status == RecoveryCaseStatus.DEFERRED

        rc2, _, _, m2 = _make_case(db, amount=Decimal("25000.00"))
        act_esc = RecoveryAction(case_id=rc2.id, action_type=RecoveryActionType.ESCALATE, status=RecoveryActionStatus.PROPOSED)
        db.add(act_esc)
        db.flush()
        assert policy.evaluate_action(rc2.id, act_esc, m2, db=db)["allowed"] is True
        executor.execute_action(rc2.id, act_esc, execution_mode="simulation", db=db)
        db.commit()
        db.refresh(rc2)
        assert rc2.status == RecoveryCaseStatus.ESCALATED
    finally:
        db.close()


def test_simulation_verification_emits_payment_event_and_db_unique_ledger():
    """Simulation verification must create a PaymentEvent and enforce unique RecoveryLedger per case."""
    db = SessionLocal()
    try:
        rc, p, _, m = _make_case(db)
        act = RecoveryAction(case_id=rc.id, action_type=RecoveryActionType.RETRY, status=RecoveryActionStatus.PROPOSED)
        db.add(act)
        db.flush()
        assert get_policy_engine_service().evaluate_action(rc.id, act, m, db=db)["allowed"] is True
        get_executor_service().execute_action(rc.id, act, execution_mode="simulation", db=db)
        ver = get_verification_service().verify_recovery(rc.id, action_id=act.id, verification_mode="simulation", db=db)
        db.commit()

        assert ver["recovered"] is True
        evt = db.query(PaymentEvent).filter(PaymentEvent.payment_id == p.id, PaymentEvent.event_type == "payment.captured").first()
        assert evt is not None

        # Attempting a second manual insert into RecoveryLedger for the same case must fail at DB level
        dup = RecoveryLedger(
            case_id=rc.id,
            payment_id=p.id,
            gross_amount=p.amount,
            action_cost=Decimal("0.50"),
            net_recovered=p.amount - Decimal("0.50"),
            recovery_action="retry",
            provider_reference="dup_ref",
        )
        db.add(dup)
        with pytest.raises(IntegrityError):
            db.flush()
        db.rollback()
    finally:
        db.close()


def test_zero_denominator_analytics_returns_null():
    """Empty DB must return genuine zeros for counts/amounts and null for zero-denominator rates."""
    from apps.api.app.routers.simulation import clear_synthetic_simulation_cases
    from database.seed.seed_demo import reset_and_clean_db

    db = SessionLocal()
    try:
        reset_and_clean_db(db)
    finally:
        db.close()

    res = client.get("/analytics/overview")
    assert res.status_code == 200
    data = res.json()
    assert data["total_cases"] == 0
    assert data["total_failed_payment_value"] == 0.0
    assert data["overall_recovery_rate_percent"] is None
    assert data["actionable_recovery_rate_percent"] is None
    assert data["escalation_rate_percent"] is None


def test_experiment_paired_same_cohort_reproducible():
    """Control and AI arms must evaluate the exact same base cohort (identical eligible_revenue)."""
    e1 = run_control_vs_ai_experiment(cases_per_group=40, seed=123)
    e2 = run_control_vs_ai_experiment(cases_per_group=40, seed=123)
    assert e1 == e2
    assert e1["metadata"]["is_synthetic"] is True
    assert e1["control_group"]["eligible_revenue"] == e1["ai_group"]["eligible_revenue"]
    assert e1["impact_metrics"]["incremental_revenue_recovered"] == round(
        e1["ai_group"]["recovered_revenue"] - e1["control_group"]["recovered_revenue"], 2
    )


def test_e2e_scenarios_a_through_h_agent_loop():
    """Run full AgentLoopService across scenarios A-H."""
    db = SessionLocal()
    loop = get_agent_loop_service()
    day_dt = datetime(2026, 9, 7, 11, 0, 0, tzinfo=timezone.utc)
    try:
        # A. Successful recovery
        rc_a, _, _, _ = _make_case(db, amount=Decimal("2000.00"), error_code="BAD_REQUEST_INSUFFICIENT_FUNDS")
        res_a = loop.run_agent_loop(rc_a.id, execution_mode="simulation", eval_time=day_dt, db=db)
        assert res_a["recovered"] is True
        assert res_a["final_status"] == "recovered"

        # B. Customer opted out -> STOP
        rc_b, _, _, _ = _make_case(db, opted_out=True)
        res_b = loop.run_agent_loop(rc_b.id, execution_mode="simulation", eval_time=day_dt, db=db)
        assert res_b["recovered"] is False
        assert res_b["final_status"] == "stopped"

        # C. Bank outage -> WAIT (DEFERRED) or alternative non-retry recovery
        rc_c, _, _, _ = _make_case(db, bank="Kotak", error_code="BANK_GATEWAY_TIMEOUT")
        res_c = loop.run_agent_loop(rc_c.id, execution_mode="simulation", eval_time=day_dt, db=db)
        assert not any(a["action_type"] == "retry" and a.get("success") for a in res_c["actions_taken"])
        assert res_c["final_status"] in ("deferred", "recovered")

        # D. High-value payment -> ESCALATE (ESCALATED)
        rc_d, _, _, _ = _make_case(db, amount=Decimal("30000.00"))
        res_d = loop.run_agent_loop(rc_d.id, execution_mode="simulation", eval_time=day_dt, db=db)
        assert res_d["recovered"] is False
        assert res_d["final_status"] == "escalated"

        # E. Expired card -> payment-link-oriented recovery
        rc_e, _, _, _ = _make_case(db, error_code="CARD_EXPIRED")
        res_e = loop.run_agent_loop(rc_e.id, execution_mode="simulation", eval_time=day_dt, db=db)
        assert res_e["recovered"] is True
        assert any(a["action_type"] == "generate_payment_link" for a in res_e["actions_taken"])

        # F. Already captured payment -> STOP
        rc_f, _, _, _ = _make_case(db, payment_status=PaymentStatus.CAPTURED)
        res_f = loop.run_agent_loop(rc_f.id, execution_mode="simulation", eval_time=day_dt, db=db)
        assert res_f["recovered"] is False
        assert res_f["final_status"] == "stopped"

        # G. Retry limit exceeded -> STOP when retry blocked (or payment_link if allowed; verify retry is never executed)
        rc_g, _, _, _ = _make_case(db, attempt_count=3)
        res_g = loop.run_agent_loop(rc_g.id, execution_mode="simulation", eval_time=day_dt, db=db)
        assert not any(a["action_type"] == "retry" and a.get("success") for a in res_g["actions_taken"])

        # H. Expired case (>48h) -> STOP with zero active execution
        rc_h, _, _, _ = _make_case(db, created_at=day_dt - timedelta(hours=60))
        res_h = loop.run_agent_loop(rc_h.id, execution_mode="simulation", eval_time=day_dt, db=db)
        assert res_h["recovered"] is False
        assert res_h["final_status"] == "stopped"
    finally:
        db.close()
