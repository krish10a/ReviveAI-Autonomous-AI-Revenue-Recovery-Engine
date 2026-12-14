"""
Read-optimized query & synchronous case-operation helpers for Stitch UI routes.
All metrics, predictions, policy decisions, execution states, and timelines come strictly from live DB records.
"""

import json
import logging
from decimal import Decimal
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy import func, or_, desc, asc
from sqlalchemy.orm import Session

from ..config import get_action_cost
from ..models.recovery_case import RecoveryCase, RecoveryCaseStatus
from ..models.customer import Customer
from ..models.payment import Payment
from ..models.failure_diagnosis import FailureDiagnosis
from ..models.recovery_prediction import RecoveryPrediction
from ..models.policy_decision import PolicyDecision, PolicyDecisionResult
from ..models.recovery_action import RecoveryAction, RecoveryActionType, RecoveryActionStatus
from ..models.recovery_ledger import RecoveryLedger
from ..models.audit_log import AuditLog
from ..services.diagnosis import get_failure_diagnosis_service
from ..services.prediction import get_prediction_service
from ..services.policy import get_policy_engine_service
from ..services.executor import get_executor_service
from ..services.verification import get_verification_service
from ..services.timeline import get_timeline_service

logger = logging.getLogger(__name__)

ACTIVE_CANDIDATES = [
    RecoveryActionType.RETRY,
    RecoveryActionType.GENERATE_PAYMENT_LINK,
    RecoveryActionType.SEND_NOTIFICATION,
]


def _enum_val(v: Any) -> Optional[str]:
    if v is None:
        return None
    return v.value if hasattr(v, "value") else str(v)


def _iso(dt: Optional[datetime]) -> Optional[str]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc).isoformat()
    return dt.isoformat()


def _parse_json_safe(raw: Optional[str]) -> Optional[Dict[str, Any]]:
    if not raw:
        return None
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {"raw": raw}
    except Exception:
        return {"raw": raw}


def search_recovery_cases(
    db: Session,
    page: int = 1,
    limit: int = 12,
    search: Optional[str] = None,
    status: Optional[str] = None,
    failure_reason: Optional[str] = None,
    sort_by: str = "created_at",
    sort_dir: str = "desc",
) -> Dict[str, Any]:
    """Paginated, filtered, and joined recovery case listing from live DB."""
    page = max(1, page)
    limit = max(1, min(100, limit))

    base_q = (
        db.query(RecoveryCase, Customer, Payment)
        .join(Customer, RecoveryCase.customer_id == Customer.id)
        .join(Payment, RecoveryCase.payment_id == Payment.id)
    )

    if status and status.lower() != "all":
        try:
            status_enum = RecoveryCaseStatus(status.lower())
            base_q = base_q.filter(RecoveryCase.status == status_enum)
        except ValueError:
            pass

    if failure_reason and failure_reason.lower() != "all":
        base_q = base_q.filter(
            or_(
                Payment.error_code == failure_reason,
                RecoveryCase.failure_category == failure_reason,
            )
        )

    if search and search.strip():
        term = f"%{search.strip()}%"
        filters = [
            Customer.name.ilike(term),
            Payment.error_code.ilike(term),
            Payment.bank.ilike(term),
            Payment.razorpay_payment_id.ilike(term),
            RecoveryCase.scenario_key.ilike(term),
            RecoveryCase.failure_category.ilike(term),
        ]
        if search.strip().lstrip("#").isdigit():
            filters.append(RecoveryCase.id == int(search.strip().lstrip("#")))
        base_q = base_q.filter(or_(*filters))

    total = base_q.count()
    pages = max(1, (total + limit - 1) // limit)
    offset = (page - 1) * limit

    sort_col = RecoveryCase.amount if sort_by == "amount" else RecoveryCase.created_at
    order_expr = asc(sort_col) if sort_dir.lower() == "asc" else desc(sort_col)

    rows = base_q.order_by(order_expr, desc(RecoveryCase.id)).offset(offset).limit(limit).all()

    case_ids = [rc.id for rc, _, _ in rows]
    latest_actions: Dict[int, RecoveryAction] = {}
    latest_decisions: Dict[int, PolicyDecision] = {}
    ledgers: Dict[int, RecoveryLedger] = {}

    if case_ids:
        for act in (
            db.query(RecoveryAction)
            .filter(RecoveryAction.case_id.in_(case_ids))
            .order_by(RecoveryAction.id.desc())
            .all()
        ):
            if act.case_id not in latest_actions:
                latest_actions[act.case_id] = act

        for dec in (
            db.query(PolicyDecision)
            .filter(PolicyDecision.case_id.in_(case_ids))
            .order_by(PolicyDecision.id.desc())
            .all()
        ):
            if dec.case_id not in latest_decisions:
                latest_decisions[dec.case_id] = dec

        for led in (
            db.query(RecoveryLedger)
            .filter(RecoveryLedger.case_id.in_(case_ids))
            .all()
        ):
            ledgers[led.case_id] = led

    items: List[Dict[str, Any]] = []
    for rc, cust, pay in rows:
        act = latest_actions.get(rc.id)
        dec = latest_decisions.get(rc.id)
        led = ledgers.get(rc.id)
        items.append({
            "id": rc.id,
            "scenario_key": rc.scenario_key,
            "customer_id": cust.id,
            "customer_name": cust.name,
            "customer_opted_out": bool(cust.opted_out),
            "payment_id": pay.id,
            "razorpay_payment_id": pay.razorpay_payment_id,
            "amount": float(rc.amount),
            "currency": rc.currency or "INR",
            "status": _enum_val(rc.status),
            "payment_status": _enum_val(pay.status),
            "payment_method": _enum_val(pay.method),
            "bank": pay.bank,
            "error_code": pay.error_code,
            "failure_category": rc.failure_category,
            "recovery_probability": float(rc.recovery_probability) if rc.recovery_probability is not None else None,
            "expected_recovery": float(rc.expected_recovery) if rc.expected_recovery is not None else None,
            "attempt_count": int(rc.attempt_count or 0),
            "recovered_amount": float(rc.recovered_amount) if rc.recovered_amount is not None else None,
            "latest_action": _enum_val(act.action_type) if act else None,
            "latest_action_status": _enum_val(act.status) if act else None,
            "policy_result": _enum_val(dec.result) if dec else None,
            "verified_net_recovered": float(led.net_recovered) if led else None,
            "created_at": _iso(rc.created_at),
            "updated_at": _iso(rc.updated_at),
        })

    # Status distribution across all cases
    status_counts_raw = (
        db.query(RecoveryCase.status, func.count(RecoveryCase.id))
        .group_by(RecoveryCase.status)
        .all()
    )
    status_counts = {_enum_val(st): int(cnt) for st, cnt in status_counts_raw if st is not None}

    distinct_reasons = [
        r[0]
        for r in db.query(Payment.error_code)
        .join(RecoveryCase, RecoveryCase.payment_id == Payment.id)
        .filter(Payment.error_code.isnot(None))
        .distinct()
        .order_by(Payment.error_code.asc())
        .all()
        if r[0]
    ]

    return {
        "items": items,
        "total": total,
        "page": page,
        "limit": limit,
        "pages": pages,
        "status_counts": status_counts,
        "failure_reasons": distinct_reasons,
    }


def get_recovery_case_detail(db: Session, case_id: int) -> Optional[Dict[str, Any]]:
    """Aggregate complete live DB state for a single recovery case."""
    rc = db.query(RecoveryCase).filter(RecoveryCase.id == case_id).first()
    if not rc:
        return None

    cust = db.query(Customer).filter(Customer.id == rc.customer_id).first()
    pay = db.query(Payment).filter(Payment.id == rc.payment_id).first()
    if not cust or not pay:
        return None

    diag = (
        db.query(FailureDiagnosis)
        .filter(FailureDiagnosis.case_id == case_id)
        .order_by(FailureDiagnosis.id.desc())
        .first()
    )

    pred_service = get_prediction_service()
    model_status = pred_service.get_model_status()
    model_source = "trained_ml" if model_status.get("is_trained") else "fallback_heuristic"

    # Latest prediction row per action_type
    all_preds = (
        db.query(RecoveryPrediction)
        .filter(RecoveryPrediction.case_id == case_id)
        .order_by(RecoveryPrediction.id.desc())
        .all()
    )
    latest_pred_by_action: Dict[str, RecoveryPrediction] = {}
    for p in all_preds:
        if p.action_type not in latest_pred_by_action:
            latest_pred_by_action[p.action_type] = p

    policy_service = get_policy_engine_service()
    predictions_list: List[Dict[str, Any]] = []
    amount_float = float(rc.amount)
    for act_key, pred_row in latest_pred_by_action.items():
        prob = float(pred_row.probability)
        cost = float(get_action_cost(act_key))
        ev = round((prob * amount_float) - cost, 2)
        try:
            sim_policy = policy_service.simulate_policy(
                case_id=case_id,
                proposed_action=act_key,
                db=db,
            )
            eligible = bool(sim_policy["allowed"])
            policy_note = sim_policy["primary_reason"]
            violations = sim_policy["rule_violations"]
        except Exception:
            eligible = False
            policy_note = "Policy check unavailable"
            violations = []

        predictions_list.append({
            "id": pred_row.id,
            "action_type": act_key,
            "probability": round(prob, 4),
            "confidence": float(pred_row.confidence) if pred_row.confidence is not None else None,
            "action_cost": round(cost, 2),
            "expected_value": ev,
            "model_source": model_source,
            "model_version": model_status.get("version"),
            "eligible": eligible,
            "policy_note": policy_note,
            "rule_violations": violations,
            "created_at": _iso(pred_row.created_at),
        })

    predictions_list.sort(key=lambda x: x["expected_value"], reverse=True)

    # Latest actions & decisions
    actions = (
        db.query(RecoveryAction)
        .filter(RecoveryAction.case_id == case_id)
        .order_by(RecoveryAction.id.desc())
        .all()
    )
    latest_action = actions[0] if actions else None

    decisions = (
        db.query(PolicyDecision)
        .filter(PolicyDecision.case_id == case_id)
        .order_by(PolicyDecision.id.desc())
        .all()
    )
    latest_decision = decisions[0] if decisions else None

    ledger = (
        db.query(RecoveryLedger)
        .filter(RecoveryLedger.case_id == case_id)
        .order_by(RecoveryLedger.id.desc())
        .first()
    )

    # Determine verification state cleanly
    if ledger or (latest_action and latest_action.status == RecoveryActionStatus.VERIFIED):
        verif_state = "verified"
    elif rc.status == RecoveryCaseStatus.DEFERRED:
        verif_state = "deferred"
    elif latest_action and latest_action.status == RecoveryActionStatus.FAILED:
        verif_state = "failed"
    elif latest_action and latest_action.status == RecoveryActionStatus.EXECUTED:
        verif_state = "pending"
    else:
        verif_state = "none"

    timeline = get_timeline_service().get_timeline_for_case(case_id)

    # Reconstruct policy_decision display
    policy_obj: Optional[Dict[str, Any]] = None
    if latest_decision:
        dec_action = next((a for a in actions if a.id == latest_decision.action_id), latest_action)
        proposed_act = _enum_val(dec_action.action_type) if dec_action else None
        is_allowed = latest_decision.result == PolicyDecisionResult.ALLOWED
        final_act = _enum_val(latest_action.action_type) if latest_action else proposed_act
        policy_obj = {
            "id": latest_decision.id,
            "proposed_action": proposed_act,
            "result": _enum_val(latest_decision.result),
            "allowed": is_allowed,
            "rule_name": latest_decision.rule_name,
            "reason": latest_decision.reason,
            "final_action": final_act,
            "created_at": _iso(latest_decision.created_at),
        }

    return {
        "case": {
            "id": rc.id,
            "scenario_key": rc.scenario_key,
            "amount": amount_float,
            "currency": rc.currency or "INR",
            "status": _enum_val(rc.status),
            "failure_category": rc.failure_category,
            "recovery_probability": float(rc.recovery_probability) if rc.recovery_probability is not None else None,
            "expected_recovery": float(rc.expected_recovery) if rc.expected_recovery is not None else None,
            "attempt_count": int(rc.attempt_count or 0),
            "recovered_amount": float(rc.recovered_amount) if rc.recovered_amount is not None else None,
            "created_at": _iso(rc.created_at),
            "updated_at": _iso(rc.updated_at),
            "closed_at": _iso(rc.closed_at),
        },
        "customer": {
            "id": cust.id,
            "name": cust.name,
            "email": cust.email,
            "phone": cust.phone,
            "opted_out": bool(cust.opted_out),
            "segment": getattr(cust, "segment", None),
        },
        "payment": {
            "id": pay.id,
            "razorpay_payment_id": pay.razorpay_payment_id,
            "amount": float(pay.amount),
            "currency": pay.currency or "INR",
            "status": _enum_val(pay.status),
            "method": _enum_val(pay.method),
            "bank": pay.bank,
            "error_code": pay.error_code,
            "error_description": pay.error_description,
            "attempt_count": int(pay.attempt_count or 0),
            "created_at": _iso(pay.created_at),
        },
        "diagnosis": {
            "id": diag.id,
            "category": diag.category,
            "confidence": float(diag.confidence),
            "customer_action_required": bool(diag.customer_action_required),
            "recommended_delay_minutes": diag.recommended_delay_minutes,
            "source": diag.source,
            "created_at": _iso(diag.created_at),
        } if diag else None,
        "predictions": predictions_list,
        "model_status": {
            "is_trained": bool(model_status.get("is_trained")),
            "source": model_source,
            "version": model_status.get("version"),
            "algorithm": model_status.get("algorithm"),
        },
        "policy_decision": policy_obj,
        "latest_action": {
            "id": latest_action.id,
            "action_type": _enum_val(latest_action.action_type),
            "status": _enum_val(latest_action.status),
            "execution_mode": latest_action.execution_mode,
            "reason": latest_action.reason,
            "predicted_success_probability": float(latest_action.predicted_success_probability) if latest_action.predicted_success_probability is not None else None,
            "expected_value": float(latest_action.expected_value) if latest_action.expected_value is not None else None,
            "scheduled_at": _iso(latest_action.scheduled_at),
            "executed_at": _iso(latest_action.executed_at),
            "verified_at": _iso(latest_action.verified_at),
            "result": _parse_json_safe(latest_action.result),
            "created_at": _iso(latest_action.created_at),
        } if latest_action else None,
        "verification": {
            "status": verif_state,
            "ledger": {
                "id": ledger.id,
                "gross_amount": float(ledger.gross_amount),
                "action_cost": float(ledger.action_cost),
                "net_recovered": float(ledger.net_recovered),
                "recovery_action": ledger.recovery_action,
                "provider_reference": ledger.provider_reference,
                "recovered_at": _iso(ledger.recovered_at),
            } if ledger else None,
        },
        "timeline": timeline,
    }


def evaluate_case_sync(db: Session, case_id: int) -> Dict[str, Any]:
    """Run synchronous Diagnosis -> ML Prediction -> Policy Evaluation without executing money movement."""
    from ..models.merchant import Merchant

    rc = db.query(RecoveryCase).filter(RecoveryCase.id == case_id).first()
    if not rc:
        raise ValueError(f"Recovery case #{case_id} not found")
    merchant = db.query(Merchant).filter(Merchant.id == rc.merchant_id).first()
    if not merchant:
        raise ValueError("Merchant not found for recovery case")

    diag_res = get_failure_diagnosis_service().diagnose_failure(case_id=case_id, diagnosis_mode="rule_based", db=db)
    if not diag_res.get("success"):
        raise RuntimeError(diag_res.get("error", "Diagnosis failed"))

    pred_res = get_prediction_service().predict_recovery(case_id=case_id, prediction_mode="ml_model", db=db)
    if not pred_res.get("success"):
        raise RuntimeError(pred_res.get("error", "Prediction failed"))

    preds = pred_res["predictions"]
    amount = float(rc.amount)
    best_cand = None
    best_ev = float("-inf")
    for act_enum in ACTIVE_CANDIDATES:
        pdata = preds.get(act_enum.value)
        if not pdata:
            continue
        prob = float(pdata["probability"])
        ev = float(pdata.get("expected_value", (prob * amount) - float(get_action_cost(act_enum))))
        if ev > best_ev:
            best_ev = ev
            best_cand = (act_enum, prob, ev, pdata.get("reasoning", f"EV=₹{ev:.2f} (P={prob:.2f})"))

    policy_service = get_policy_engine_service()
    if best_cand is not None:
        act_enum, prob, ev, reason = best_cand
        proposed = RecoveryAction(
            case_id=case_id,
            action_type=act_enum,
            reason=reason,
            predicted_success_probability=Decimal(str(round(prob, 2))),
            expected_value=Decimal(str(round(ev, 2))),
            status=RecoveryActionStatus.PROPOSED,
        )
        db.add(proposed)
        db.flush()
        policy_service.evaluate_action(case_id=case_id, action=proposed, merchant=merchant, db=db)

    db.commit()
    detail = get_recovery_case_detail(db, case_id)
    assert detail is not None
    return detail


def execute_case_sync(db: Session, case_id: int) -> Dict[str, Any]:
    """Verify policy approval and execute + independently verify the bounded action."""
    from ..models.merchant import Merchant

    rc = db.query(RecoveryCase).filter(RecoveryCase.id == case_id).first()
    if not rc:
        raise ValueError(f"Recovery case #{case_id} not found")
    if rc.status in [RecoveryCaseStatus.RECOVERED, RecoveryCaseStatus.STOPPED, RecoveryCaseStatus.EXPIRED]:
        raise ValueError(f"Case #{case_id} is already in terminal status '{rc.status.value}'")

    merchant = db.query(Merchant).filter(Merchant.id == rc.merchant_id).first()
    if not merchant:
        raise ValueError("Merchant not found")

    # Find latest approved action, or evaluate synchronously first
    action = (
        db.query(RecoveryAction)
        .filter(RecoveryAction.case_id == case_id)
        .order_by(RecoveryAction.id.desc())
        .first()
    )
    if not action or action.status == RecoveryActionStatus.EXECUTED:
        evaluate_case_sync(db, case_id)
        action = (
            db.query(RecoveryAction)
            .filter(RecoveryAction.case_id == case_id)
            .order_by(RecoveryAction.id.desc())
            .first()
        )

    if not action:
        raise ValueError("No recovery action available for execution")

    # If latest proposed action was DENIED by policy, route to the policy fallback bounded action
    if action.status == RecoveryActionStatus.DENIED:
        eval_res = get_policy_engine_service().simulate_policy(
            case_id=case_id,
            proposed_action=_enum_val(action.action_type) or "retry",
            db=db,
        )
        fallback_str = eval_res.get("fallback_recommended_action", "stop")
        fallback_enum = RecoveryActionType(fallback_str)
        fallback_action = RecoveryAction(
            case_id=case_id,
            action_type=fallback_enum,
            reason=f"Policy fallback override: {eval_res.get('primary_reason')}",
            predicted_success_probability=Decimal("0.00"),
            expected_value=Decimal("0.00"),
            status=RecoveryActionStatus.PROPOSED,
        )
        db.add(fallback_action)
        db.flush()
        get_policy_engine_service().evaluate_action(case_id=case_id, action=fallback_action, merchant=merchant, db=db)
        action = fallback_action

    if action.status != RecoveryActionStatus.APPROVED:
        raise ValueError(f"Action #{action.id} is not policy-approved (status: {_enum_val(action.status)})")

    exec_res = get_executor_service().execute_action(
        action_id=action.id,
        execution_mode="simulation",
        db=db,
    )
    if exec_res.get("success") and action.action_type in ACTIVE_CANDIDATES:
        get_verification_service().verify_and_record_recovery(
            case_id=case_id,
            action_id=action.id,
            db=db,
        )

    db.commit()
    detail = get_recovery_case_detail(db, case_id)
    assert detail is not None
    return detail


def transition_case_ops(db: Session, case_id: int, target_action: str) -> Dict[str, Any]:
    """Explicit manual operations escalation or stop transition with full audit trail."""
    rc = db.query(RecoveryCase).filter(RecoveryCase.id == case_id).first()
    if not rc:
        raise ValueError(f"Recovery case #{case_id} not found")
    if rc.status == RecoveryCaseStatus.RECOVERED:
        raise ValueError(f"Case #{case_id} is already recovered and cannot be modified")

    target = target_action.lower()
    if target == "escalate":
        act_type = RecoveryActionType.ESCALATE
        rc.status = RecoveryCaseStatus.ESCALATED
        reason = "Escalated to human operations from Case Detail console"
        rule_name = "manual_ops_escalation"
    elif target == "stop":
        act_type = RecoveryActionType.STOP
        rc.status = RecoveryCaseStatus.STOPPED
        rc.closed_at = datetime.now(timezone.utc)
        reason = "Recovery terminated by operator from Case Detail console"
        rule_name = "manual_ops_stop"
    else:
        raise ValueError(f"Unsupported transition target '{target_action}'")

    action = RecoveryAction(
        case_id=case_id,
        action_type=act_type,
        reason=reason,
        predicted_success_probability=Decimal("0.00"),
        expected_value=Decimal("0.00"),
        status=RecoveryActionStatus.EXECUTED,
        execution_mode="operator_manual",
        executed_at=datetime.now(timezone.utc),
        result=json.dumps({"operator_action": target, "status": rc.status.value}),
    )
    db.add(action)
    db.flush()

    decision = PolicyDecision(
        case_id=case_id,
        action_id=action.id,
        rule_name=rule_name,
        result=PolicyDecisionResult.ALLOWED,
        reason=reason,
    )
    db.add(decision)

    db.add(AuditLog(
        case_id=case_id,
        actor="ReviveAI::OperatorConsole",
        action=f"MANUAL_{target.upper()}",
        input_json=json.dumps({"case_id": case_id}),
        decision_json=json.dumps({"new_status": rc.status.value}),
        policy_result="ALLOWED",
    ))

    get_timeline_service().add_event_to_timeline(
        case_id=case_id,
        actor="operator_console",
        action=f"case_{target}d" if target == "escalate" else "case_stopped",
        input_data={"case_id": case_id},
        decision_data={"status": rc.status.value, "reason": reason},
        db=db,
    )

    db.commit()
    detail = get_recovery_case_detail(db, case_id)
    assert detail is not None
    return detail
