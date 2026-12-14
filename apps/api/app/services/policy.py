"""
Policy engine service for ReviveAI.
Acts as the strict, impassable hard barrier between AI proposals and execution.
Enforces all 8 deterministic guardrails with action-specific restrictions.
"""

import json
import logging
from typing import Dict, Any, List, Optional
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo
from sqlalchemy.orm import Session

from ..database import SessionLocal
from ..models.recovery_case import RecoveryCase, RecoveryCaseStatus
from ..models.payment import Payment, PaymentStatus
from ..models.customer import Customer
from ..models.merchant import Merchant
from ..models.policy_decision import PolicyDecision, PolicyDecisionResult
from ..models.recovery_action import RecoveryAction, RecoveryActionStatus
from ..models.communication import Communication
from ..models.audit_log import AuditLog
from ..config import QUIET_HOURS_START_HOUR, QUIET_HOURS_END_HOUR
from ..services.timeline import get_timeline_service

logger = logging.getLogger(__name__)

RETRY_ACTIONS = {"retry", "retry_now", "retry_later"}
CONTACT_ACTIONS = {"send_notification", "generate_payment_link", "notification", "payment_link"}
ACTIVE_RECOVERY_ACTIONS = RETRY_ACTIONS | CONTACT_ACTIONS

ALL_8_RULES = [
    "already_captured",
    "case_expired",
    "customer_opt_out",
    "merchant_amount_ceiling",
    "bank_outage_detected",
    "night_contact_window",
    "max_retries_exceeded",
    "communication_cooldown",
]


def _as_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


class PolicyEngineService:
    def check_bank_health(self, db: Session, bank_name: Optional[str]) -> Dict[str, Any]:
        """Check bank health based on rolling 15-minute failure rate."""
        if not bank_name:
            return {"status": "HEALTHY", "failure_rate": 0.0, "total_events": 0}

        cutoff = datetime.now(timezone.utc) - timedelta(minutes=15)
        payments = db.query(Payment).filter(Payment.bank == bank_name).all()
        recent_payments = [
            p for p in payments
            if p.created_at is not None and _as_utc(p.created_at) >= cutoff
        ]

        total = len(recent_payments)
        if total < 3:
            return {"status": "HEALTHY", "failure_rate": 0.0, "total_events": total}

        failed_count = sum(1 for p in recent_payments if p.status == PaymentStatus.FAILED)
        failure_rate = failed_count / total
        is_degraded = failure_rate > 0.30
        return {
            "status": "DEGRADED" if is_degraded else "HEALTHY",
            "failure_rate": round(failure_rate, 3),
            "total_events": total,
        }

    def _evaluate_rules(
        self,
        db: Session,
        recovery_case: RecoveryCase,
        payment: Payment,
        customer: Customer,
        merchant: Merchant,
        action_type_str: str,
        eval_time: Optional[datetime] = None,
        override_opted_out: Optional[bool] = None,
        override_ceiling: Optional[Decimal] = None,
        override_max_retries: Optional[int] = None,
        override_bank_outage: Optional[bool] = None,
    ) -> Dict[str, Any]:
        """Pure 8-rule deterministic evaluation returning passed/failed rules and fallback recommendation."""
        rule_violations: List[str] = []
        passed_rules: List[str] = []
        denial_reasons: List[str] = []

        is_stop = action_type_str == "stop"
        is_wait = action_type_str == "wait"
        is_escalate = action_type_str == "escalate"
        is_retry = action_type_str in RETRY_ACTIONS
        is_contact = action_type_str in CONTACT_ACTIONS
        is_active = action_type_str in ACTIVE_RECOVERY_ACTIONS

        # Rule 7: Already captured payment -> STOP only
        if payment.status in [PaymentStatus.CAPTURED, "captured"]:
            if not is_stop:
                rule_violations.append("already_captured")
                denial_reasons.append("Payment is already captured; duplicate recovery blocked")
            else:
                passed_rules.append("already_captured")
        else:
            passed_rules.append("already_captured")

        # Rule 8: Expired / closed recovery case (>48h default) -> STOP only
        expiry_hrs = merchant.case_expiry_hours or 48
        created_utc = _as_utc(recovery_case.created_at)
        now_utc = _as_utc(eval_time) or datetime.now(timezone.utc)
        is_time_expired = bool(created_utc and (now_utc - created_utc).total_seconds() / 3600.0 > expiry_hrs)
        is_terminal_status = recovery_case.status in [
            RecoveryCaseStatus.EXPIRED,
            RecoveryCaseStatus.RECOVERED,
            RecoveryCaseStatus.STOPPED,
        ]
        if is_time_expired or is_terminal_status:
            if not is_stop:
                rule_violations.append("case_expired")
                denial_reasons.append(f"Recovery case is closed or exceeded {expiry_hrs}h expiry horizon")
            else:
                passed_rules.append("case_expired")
        else:
            passed_rules.append("case_expired")

        # Rule 1: Customer opt-out -> absolute STOP (blocks all active recovery & wait; permits STOP)
        opted_out = override_opted_out if override_opted_out is not None else bool(customer.opted_out)
        if opted_out and (is_active or is_wait):
            rule_violations.append("customer_opt_out")
            denial_reasons.append("Customer has strictly opted out of automated recovery interactions")
        else:
            passed_rules.append("customer_opt_out")

        # Rule 3: Merchant amount ceiling (default ₹10,000) -> ESCALATE (blocks all autonomous active actions)
        ceiling = override_ceiling if override_ceiling is not None else Decimal(str(merchant.max_automated_amount or 10000.00))
        if is_active and Decimal(str(recovery_case.amount)) > ceiling:
            rule_violations.append("merchant_amount_ceiling")
            denial_reasons.append(
                f"Amount ₹{recovery_case.amount} exceeds automated ceiling of ₹{ceiling}; requires human escalation"
            )
        else:
            passed_rules.append("merchant_amount_ceiling")

        # Rule 2: Bank outage / degradation (>30% rolling failure rate) -> WAIT (blocks RETRY)
        if is_retry:
            bank_health = self.check_bank_health(db, payment.bank)
            has_outage_code = payment.error_code in ["BANK_GATEWAY_TIMEOUT", "05", "BANK_OUTAGE"]
            bank_degraded = (
                override_bank_outage
                if override_bank_outage is not None
                else (bank_health["status"] == "DEGRADED" or has_outage_code)
            )
            if bank_degraded:
                rule_violations.append("bank_outage_detected")
                denial_reasons.append(
                    f"Bank degradation detected for {payment.bank} (rolling failure rate {bank_health['failure_rate']*100:.0f}%). Retries blocked; policy dictates WAIT."
                )
            else:
                passed_rules.append("bank_outage_detected")
        else:
            passed_rules.append("bank_outage_detected")

        # Rule 4: Quiet hours (21:00 to 08:00 merchant-local time) -> blocks customer contact actions
        if is_contact:
            try:
                tz = ZoneInfo(merchant.timezone or "Asia/Kolkata")
            except Exception:
                tz = timezone.utc
            local_dt = now_utc.astimezone(tz)
            start_hr = merchant.contact_start_hour if merchant.contact_start_hour is not None else QUIET_HOURS_END_HOUR
            end_hr = merchant.contact_end_hour if merchant.contact_end_hour is not None else QUIET_HOURS_START_HOUR
            in_quiet_hours = local_dt.hour >= end_hr or local_dt.hour < start_hr
            if in_quiet_hours:
                rule_violations.append("night_contact_window")
                denial_reasons.append(
                    f"Local time ({local_dt.hour:02d}:{local_dt.minute:02d} {merchant.timezone or 'UTC'}) is within quiet hours ({end_hr:02d}:00-{start_hr:02d}:00)"
                )
            else:
                passed_rules.append("night_contact_window")
        else:
            passed_rules.append("night_contact_window")

        # Rule 5: Maximum 3 retry attempts
        max_retries = override_max_retries if override_max_retries is not None else (merchant.max_retries or 3)
        if is_retry and (recovery_case.attempt_count or 0) >= max_retries:
            rule_violations.append("max_retries_exceeded")
            denial_reasons.append(f"Maximum allowed retries ({max_retries}) already reached")
        else:
            passed_rules.append("max_retries_exceeded")

        # Rule 6: Minimum 2-hour communication cooldown
        if is_contact:
            cooldown_hrs = merchant.message_cooldown_hours if merchant.message_cooldown_hours is not None else 2
            cooldown_cutoff = now_utc - timedelta(hours=cooldown_hrs)
            comms = db.query(Communication).filter(Communication.customer_id == customer.id).all()
            recent_comm = any(
                c.sent_at is not None and _as_utc(c.sent_at) >= cooldown_cutoff
                for c in comms
            )
            if recent_comm:
                rule_violations.append("communication_cooldown")
                denial_reasons.append(f"Customer was contacted within cooldown period ({cooldown_hrs} hours)")
            else:
                passed_rules.append("communication_cooldown")
        else:
            passed_rules.append("communication_cooldown")

        allowed = len(rule_violations) == 0
        primary_reason = denial_reasons[0] if denial_reasons else "All 8 policy guardrails passed"

        if "already_captured" in rule_violations or "customer_opt_out" in rule_violations or "case_expired" in rule_violations or "max_retries_exceeded" in rule_violations:
            fallback_action = "stop"
        elif "merchant_amount_ceiling" in rule_violations:
            fallback_action = "escalate"
        elif "bank_outage_detected" in rule_violations or "night_contact_window" in rule_violations or "communication_cooldown" in rule_violations:
            fallback_action = "wait"
        else:
            fallback_action = action_type_str if allowed else "stop"

        return {
            "allowed": allowed,
            "denied_reason": primary_reason if not allowed else None,
            "primary_reason": primary_reason,
            "rule_violations": rule_violations,
            "passed_rules": passed_rules,
            "fallback_recommended_action": fallback_action,
            "proposed_action": action_type_str,
        }

    def simulate_policy(
        self,
        case_id: int,
        proposed_action: str = "retry",
        amount_ceiling: Optional[float] = None,
        max_retries: Optional[int] = None,
        customer_opted_out: Optional[bool] = None,
        simulate_bank_outage: Optional[bool] = None,
        eval_time: Optional[datetime] = None,
        db: Optional[Session] = None,
    ) -> Dict[str, Any]:
        """Non-mutating Policy Lab evaluation using all 8 canonical guardrails."""
        should_close = False
        if db is None:
            db = SessionLocal()
            should_close = True
        try:
            recovery_case = db.query(RecoveryCase).filter(RecoveryCase.id == case_id).first()
            if not recovery_case:
                raise ValueError(f"Recovery case {case_id} not found")
            payment = db.query(Payment).filter(Payment.id == recovery_case.payment_id).first()
            customer = db.query(Customer).filter(Customer.id == recovery_case.customer_id).first()
            merchant = db.query(Merchant).filter(Merchant.id == recovery_case.merchant_id).first()
            if not payment or not customer or not merchant:
                raise ValueError(f"Incomplete relational context for case {case_id}")

            return self._evaluate_rules(
                db=db,
                recovery_case=recovery_case,
                payment=payment,
                customer=customer,
                merchant=merchant,
                action_type_str=proposed_action.lower(),
                eval_time=eval_time,
                override_opted_out=customer_opted_out,
                override_ceiling=Decimal(str(amount_ceiling)) if amount_ceiling is not None else None,
                override_max_retries=max_retries,
                override_bank_outage=simulate_bank_outage,
            )
        finally:
            if should_close:
                db.close()

    def simulate_standalone_policy(
        self,
        payment_amount: float = 2499.00,
        amount_ceiling: float = 10000.00,
        simulate_bank_outage: bool = False,
        contact_hour_ist: int = 14,
        retry_count: int = 1,
        max_retries: int = 3,
        last_contact_hours_ago: Optional[float] = 4.0,
        customer_opted_out: bool = False,
        already_captured: bool = False,
        case_age_hours: float = 2.0,
        proposed_action: str = "retry",
    ) -> Dict[str, Any]:
        """Pure parameter-driven Policy Lab evaluation across all 8 canonical guardrails (zero DB mutation)."""
        action_type_str = (proposed_action or "retry").lower()
        rule_violations: List[str] = []
        passed_rules: List[str] = []
        denial_reasons: List[str] = []

        is_stop = action_type_str == "stop"
        is_wait = action_type_str == "wait"
        is_retry = action_type_str in RETRY_ACTIONS
        is_contact = action_type_str in CONTACT_ACTIONS
        is_active = action_type_str in ACTIVE_RECOVERY_ACTIONS

        # Rule 7: Already captured
        if already_captured and not is_stop:
            rule_violations.append("already_captured")
            denial_reasons.append("Payment is already captured; duplicate recovery blocked")
        else:
            passed_rules.append("already_captured")

        # Rule 8: Case expiry (>48h default)
        if case_age_hours > 48.0 and not is_stop:
            rule_violations.append("case_expired")
            denial_reasons.append(f"Case age ({case_age_hours:.1f}h) exceeded 48h expiry horizon")
        else:
            passed_rules.append("case_expired")

        # Rule 1: Customer opt-out
        if customer_opted_out and (is_active or is_wait):
            rule_violations.append("customer_opt_out")
            denial_reasons.append("Customer has strictly opted out of automated recovery interactions")
        else:
            passed_rules.append("customer_opt_out")

        # Rule 3: Merchant amount ceiling
        if is_active and Decimal(str(payment_amount)) > Decimal(str(amount_ceiling)):
            rule_violations.append("merchant_amount_ceiling")
            denial_reasons.append(
                f"Amount ₹{payment_amount:,.2f} exceeds automated ceiling of ₹{amount_ceiling:,.2f}; requires human escalation"
            )
        else:
            passed_rules.append("merchant_amount_ceiling")

        # Rule 2: Bank outage
        if is_retry and simulate_bank_outage:
            rule_violations.append("bank_outage_detected")
            denial_reasons.append("Bank degradation detected (>30% rolling failure rate). Retries blocked; policy dictates WAIT.")
        else:
            passed_rules.append("bank_outage_detected")

        # Rule 4: Quiet hours (21:00 to 08:00 IST)
        hour_norm = int(contact_hour_ist) % 24
        if is_contact and (hour_norm >= QUIET_HOURS_START_HOUR or hour_norm < QUIET_HOURS_END_HOUR):
            rule_violations.append("night_contact_window")
            denial_reasons.append(
                f"Local time ({hour_norm:02d}:00 Asia/Kolkata) is within quiet hours ({QUIET_HOURS_START_HOUR:02d}:00-{QUIET_HOURS_END_HOUR:02d}:00)"
            )
        else:
            passed_rules.append("night_contact_window")

        # Rule 5: Maximum retries
        if is_retry and retry_count >= max_retries:
            rule_violations.append("max_retries_exceeded")
            denial_reasons.append(f"Maximum allowed retries ({max_retries}) already reached (current: {retry_count})")
        else:
            passed_rules.append("max_retries_exceeded")

        # Rule 6: Communication cooldown (2h minimum)
        if is_contact and last_contact_hours_ago is not None and last_contact_hours_ago < 2.0:
            rule_violations.append("communication_cooldown")
            denial_reasons.append(
                f"Customer was contacted {last_contact_hours_ago:.1f}h ago within 2.0h cooldown period"
            )
        else:
            passed_rules.append("communication_cooldown")

        allowed = len(rule_violations) == 0
        primary_reason = denial_reasons[0] if denial_reasons else "All 8 policy guardrails passed"

        if "already_captured" in rule_violations or "customer_opt_out" in rule_violations or "case_expired" in rule_violations or "max_retries_exceeded" in rule_violations:
            fallback_action = "stop"
        elif "merchant_amount_ceiling" in rule_violations:
            fallback_action = "escalate"
        elif "bank_outage_detected" in rule_violations or "night_contact_window" in rule_violations or "communication_cooldown" in rule_violations:
            fallback_action = "wait"
        else:
            fallback_action = action_type_str if allowed else "stop"

        return {
            "allowed": allowed,
            "denied_reason": primary_reason if not allowed else None,
            "primary_reason": primary_reason,
            "rule_violations": rule_violations,
            "passed_rules": passed_rules,
            "fallback_recommended_action": fallback_action,
            "proposed_action": action_type_str,
        }

    def evaluate_action(
        self,
        case_id: int,
        action: RecoveryAction,
        merchant: Merchant,
        eval_time: Optional[datetime] = None,
        db: Optional[Session] = None,
    ) -> Dict[str, Any]:
        """
        Evaluate proposed recovery action against all 8 business guardrails.
        Persists PolicyDecision and updates action.status to APPROVED or DENIED.
        """
        action_type_str = action.action_type.value if hasattr(action.action_type, "value") else str(action.action_type).lower()
        logger.info(f"PolicyEngine evaluating action '{action_type_str}' for case #{case_id}")

        should_close = False
        if db is None:
            db = SessionLocal()
            should_close = True
        try:
            recovery_case = db.query(RecoveryCase).filter(RecoveryCase.id == case_id).first()
            if not recovery_case:
                raise ValueError(f"Recovery case {case_id} not found")

            payment = db.query(Payment).filter(Payment.id == recovery_case.payment_id).first()
            customer = db.query(Customer).filter(Customer.id == recovery_case.customer_id).first()
            if not payment or not customer:
                raise ValueError(f"Incomplete relational context for case {case_id}")

            eval_res = self._evaluate_rules(
                db=db,
                recovery_case=recovery_case,
                payment=payment,
                customer=customer,
                merchant=merchant,
                action_type_str=action_type_str,
                eval_time=eval_time,
            )

            allowed = eval_res["allowed"]
            rule_violations = eval_res["rule_violations"]
            primary_reason = eval_res["primary_reason"]

            if not hasattr(action, "id") or not action.id:
                db.add(action)
                db.flush()
                target_action = action
            else:
                target_action = db.query(RecoveryAction).filter(RecoveryAction.id == action.id).first() or db.merge(action)

            target_action.status = RecoveryActionStatus.APPROVED if allowed else RecoveryActionStatus.DENIED
            action.status = target_action.status

            policy_decision = PolicyDecision(
                case_id=case_id,
                action_id=target_action.id,
                rule_name=";".join(rule_violations) if rule_violations else "policy_pass",
                result=PolicyDecisionResult.ALLOWED if allowed else PolicyDecisionResult.DENIED,
                reason=primary_reason,
            )
            db.add(policy_decision)
            db.flush()

            timeline_service = get_timeline_service()
            timeline_service.add_event_to_timeline(
                case_id=case_id,
                actor="ReviveAI::PolicyEngine",
                action="EVALUATE_POLICY",
                input_data={
                    "scenario": recovery_case.scenario_key,
                    "proposed_action": action_type_str,
                    "amount": float(recovery_case.amount),
                },
                decision_data={
                    "result": "ALLOWED" if allowed else "DENIED",
                    "reason": primary_reason,
                    "rule_violations": rule_violations,
                    "passed_rules": eval_res["passed_rules"],
                    "fallback_recommended_action": eval_res["fallback_recommended_action"],
                },
                db=db,
            )

            db.add(AuditLog(
                case_id=case_id,
                actor="ReviveAI::PolicyEngine",
                action="EVALUATE_POLICY",
                input_json=json.dumps({"action_id": action.id, "proposed_action": action_type_str}),
                decision_json=json.dumps(eval_res),
                policy_result="ALLOWED" if allowed else "DENIED",
            ))

            if should_close:
                db.commit()
            else:
                db.flush()

            eval_res["policy_decision_id"] = policy_decision.id
            return eval_res

        except Exception as e:
            if should_close:
                db.rollback()
            logger.error(f"Policy evaluation error for case #{case_id}: {str(e)}", exc_info=True)
            raise
        finally:
            if should_close:
                db.close()


policy_engine_service = PolicyEngineService()


def get_policy_engine_service() -> PolicyEngineService:
    return policy_engine_service
