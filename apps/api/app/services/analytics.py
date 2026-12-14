"""
Analytics Service for ReviveAI.
Computes all financial and operational metrics strictly from live database state.
Zero placeholders, zero artificial min() clamping, and null rates on zero denominators.
"""

import logging
from typing import Dict, Any, List, Optional
from datetime import datetime, timezone
from sqlalchemy import func, case

from ..database import SessionLocal
from ..models.recovery_case import RecoveryCase, RecoveryCaseStatus
from ..models.payment import Payment
from ..models.recovery_action import RecoveryAction, RecoveryActionType, RecoveryActionStatus
from ..models.policy_decision import PolicyDecision, PolicyDecisionResult
from ..models.recovery_ledger import RecoveryLedger
from ..models.failure_diagnosis import FailureDiagnosis

logger = logging.getLogger(__name__)


class LiveAnalyticsService:
    def get_recovery_overview(self) -> Dict[str, Any]:
        """Compute top-line recovery metrics directly from live database tables."""
        db = SessionLocal()
        try:
            # 1. Revenue At Risk (OPEN + DEFERRED cases)
            open_cases_agg = db.query(
                func.count(RecoveryCase.id).label("active_cases"),
                func.coalesce(func.sum(RecoveryCase.amount), 0).label("at_risk_amount"),
            ).filter(
                RecoveryCase.status.in_([RecoveryCaseStatus.OPEN, RecoveryCaseStatus.DEFERRED])
            ).first()

            active_cases = int(open_cases_agg.active_cases or 0)
            revenue_at_risk = float(open_cases_agg.at_risk_amount or 0.0)

            # 2. Total Failed Payment Value (all cases)
            total_cases_agg = db.query(
                func.count(RecoveryCase.id).label("total_cases"),
                func.coalesce(func.sum(RecoveryCase.amount), 0).label("eligible_amount"),
            ).first()

            total_cases = int(total_cases_agg.total_cases or 0)
            eligible_revenue = float(total_cases_agg.eligible_amount or 0.0)

            # 3. Policy Denials & Operational Outcomes
            policy_denials = int(db.query(func.count(PolicyDecision.id)).filter(
                PolicyDecision.result == PolicyDecisionResult.DENIED
            ).scalar() or 0)

            wait_decisions = int(db.query(func.count(RecoveryAction.id)).filter(
                RecoveryAction.action_type.in_([RecoveryActionType.WAIT, "wait"]),
                RecoveryAction.status.in_([RecoveryActionStatus.APPROVED, RecoveryActionStatus.EXECUTED, RecoveryActionStatus.VERIFIED]),
            ).scalar() or 0)

            escalated_actions = int(db.query(func.count(RecoveryAction.id)).filter(
                RecoveryAction.action_type.in_([RecoveryActionType.ESCALATE, "escalate"]),
                RecoveryAction.status.in_([RecoveryActionStatus.APPROVED, RecoveryActionStatus.EXECUTED, RecoveryActionStatus.VERIFIED]),
            ).scalar() or 0)

            stop_decisions = int(db.query(func.count(RecoveryAction.id)).filter(
                RecoveryAction.action_type.in_([RecoveryActionType.STOP, "stop"]),
                RecoveryAction.status.in_([RecoveryActionStatus.APPROVED, RecoveryActionStatus.EXECUTED, RecoveryActionStatus.VERIFIED]),
            ).scalar() or 0)

            deferred_cases_status = int(db.query(func.count(RecoveryCase.id)).filter(
                RecoveryCase.status == RecoveryCaseStatus.DEFERRED
            ).scalar() or 0)

            escalated_cases_status = int(db.query(func.count(RecoveryCase.id)).filter(
                RecoveryCase.status == RecoveryCaseStatus.ESCALATED
            ).scalar() or 0)

            escalation_rate: Optional[float] = (
                round(escalated_actions / total_cases * 100.0, 2) if total_cases > 0 else None
            )

            ACTIVE_RECOVERY_TYPES = [
                RecoveryActionType.RETRY,
                RecoveryActionType.GENERATE_PAYMENT_LINK,
                RecoveryActionType.SEND_NOTIFICATION,
            ]
            ACTIVE_ACTION_STRS = [
                "retry",
                "generate_payment_link",
                "send_notification",
                RecoveryActionType.RETRY.value,
                RecoveryActionType.GENERATE_PAYMENT_LINK.value,
                RecoveryActionType.SEND_NOTIFICATION.value,
            ]

            # Stage 2: Diagnosed cases (genuine DB query, no fallback)
            diagnosed_case_ids = db.query(FailureDiagnosis.case_id).distinct()
            diagnosed_cases = int(db.query(func.count(func.distinct(RecoveryCase.id))).filter(
                RecoveryCase.id.in_(diagnosed_case_ids)
            ).scalar() or 0)
            diagnosed_value = float(db.query(
                func.coalesce(func.sum(RecoveryCase.amount), 0)
            ).filter(
                RecoveryCase.id.in_(diagnosed_case_ids)
            ).scalar() or 0.0)

            # Stage 3: Policy-Actionable (diagnosed cases permitted for active recovery)
            actionable_case_ids_query = db.query(RecoveryAction.case_id).filter(
                RecoveryAction.case_id.in_(diagnosed_case_ids),
                RecoveryAction.action_type.in_(ACTIVE_RECOVERY_TYPES),
                RecoveryAction.status.in_([
                    RecoveryActionStatus.APPROVED,
                    RecoveryActionStatus.EXECUTED,
                    RecoveryActionStatus.VERIFIED,
                ]),
            ).distinct()

            policy_actionable_cases = int(db.query(func.count(func.distinct(RecoveryCase.id))).filter(
                RecoveryCase.id.in_(actionable_case_ids_query)
            ).scalar() or 0)

            policy_actionable_value = float(db.query(
                func.coalesce(func.sum(RecoveryCase.amount), 0)
            ).filter(
                RecoveryCase.id.in_(actionable_case_ids_query)
            ).scalar() or 0.0)

            # Stage 4: Recovery Action Allowed
            allowed_cases = policy_actionable_cases
            allowed_value = policy_actionable_value

            # Stage 5: Recovery Action Executed
            executed_case_ids_query = db.query(RecoveryAction.case_id).filter(
                RecoveryAction.case_id.in_(actionable_case_ids_query),
                RecoveryAction.action_type.in_(ACTIVE_RECOVERY_TYPES),
                RecoveryAction.status.in_([
                    RecoveryActionStatus.EXECUTED,
                    RecoveryActionStatus.VERIFIED,
                ]),
            ).distinct()

            executed_cases = int(db.query(func.count(func.distinct(RecoveryCase.id))).filter(
                RecoveryCase.id.in_(executed_case_ids_query)
            ).scalar() or 0)

            executed_value = float(db.query(
                func.coalesce(func.sum(RecoveryCase.amount), 0)
            ).filter(
                RecoveryCase.id.in_(executed_case_ids_query)
            ).scalar() or 0.0)

            # Stage 6: Independently Verified Recovery (strictly from RecoveryLedger)
            ledger_agg = db.query(
                func.count(func.distinct(RecoveryLedger.case_id)).label("recovered_cases_count"),
                func.coalesce(func.sum(RecoveryLedger.gross_amount), 0).label("gross_recovered"),
                func.coalesce(func.sum(RecoveryLedger.action_cost), 0).label("total_action_cost"),
                func.coalesce(func.sum(RecoveryLedger.net_recovered), 0).label("net_recovered"),
            ).filter(
                RecoveryLedger.case_id.in_(executed_case_ids_query),
                RecoveryLedger.recovery_action.in_(ACTIVE_ACTION_STRS),
            ).first()

            recovered_cases = int(ledger_agg.recovered_cases_count or 0)
            revenue_recovered = float(ledger_agg.gross_recovered or 0.0)

            # Total recovery action cost across all executed actions (including non-recovered attempts)
            all_ledger_cost = float(ledger_agg.total_action_cost or 0.0)
            recovery_cost = all_ledger_cost
            net_recovered = float(revenue_recovered - recovery_cost)

            # Rates (return None / null when denominator is 0)
            cost_per_rupee: Optional[float] = (
                round(recovery_cost / revenue_recovered, 4) if revenue_recovered > 0 else None
            )
            cost_per_thousand: Optional[float] = (
                round(recovery_cost / revenue_recovered * 1000.0, 2) if revenue_recovered > 0 else None
            )

            actionable_recovery_rate: Optional[float] = (
                round(revenue_recovered / policy_actionable_value * 100.0, 2)
                if policy_actionable_value > 0
                else None
            )
            overall_recovery_rate: Optional[float] = (
                round(revenue_recovered / eligible_revenue * 100.0, 2)
                if eligible_revenue > 0
                else None
            )

            remaining_unrecovered = round(max(0.0, eligible_revenue - revenue_recovered), 2)

            funnel = [
                {"stage": "Failed Payments", "count": total_cases, "amount": round(eligible_revenue, 2)},
                {"stage": "Diagnosed", "count": diagnosed_cases, "amount": round(diagnosed_value, 2)},
                {"stage": "Policy-Actionable", "count": policy_actionable_cases, "amount": round(policy_actionable_value, 2)},
                {"stage": "Recovery Action Allowed", "count": allowed_cases, "amount": round(allowed_value, 2)},
                {"stage": "Recovery Action Executed", "count": executed_cases, "amount": round(executed_value, 2)},
                {"stage": "Independently Verified Recovery", "count": recovered_cases, "amount": round(revenue_recovered, 2)},
            ]

            # Action Mix (AI Proposed vs Final Approved/Executed Outcomes)
            def _count_actions(atype: RecoveryActionType, statuses: Optional[List[RecoveryActionStatus]] = None) -> int:
                q = db.query(func.count(RecoveryAction.id)).filter(
                    RecoveryAction.action_type.in_([atype, atype.value])
                )
                if statuses is not None:
                    q = q.filter(RecoveryAction.status.in_(statuses))
                return int(q.scalar() or 0)

            out_statuses = [RecoveryActionStatus.APPROVED, RecoveryActionStatus.EXECUTED, RecoveryActionStatus.VERIFIED]
            proposed_mix = {
                "retry": _count_actions(RecoveryActionType.RETRY),
                "generate_payment_link": _count_actions(RecoveryActionType.GENERATE_PAYMENT_LINK),
                "send_notification": _count_actions(RecoveryActionType.SEND_NOTIFICATION),
                "wait": _count_actions(RecoveryActionType.WAIT),
                "stop": _count_actions(RecoveryActionType.STOP),
                "escalate": _count_actions(RecoveryActionType.ESCALATE),
            }
            approved_mix = {
                "retry": _count_actions(RecoveryActionType.RETRY, out_statuses),
                "generate_payment_link": _count_actions(RecoveryActionType.GENERATE_PAYMENT_LINK, out_statuses),
                "send_notification": _count_actions(RecoveryActionType.SEND_NOTIFICATION, out_statuses),
                "wait": wait_decisions,
                "stop": stop_decisions,
                "escalate": escalated_actions,
            }

            # Policy Guardrails Trigger Counts strictly from PolicyDecision (DENIED)
            denied_decisions = db.query(PolicyDecision).filter(
                PolicyDecision.result == PolicyDecisionResult.DENIED
            ).all()

            def _rule_count(substr: str) -> int:
                return sum(1 for d in denied_decisions if substr in (d.rule_name or "").lower())

            policy_guardrails = [
                {
                    "rule": "Customer Opt-Out",
                    "prevents": "Automated contact to opted-out users (Hard Block)",
                    "threshold": "100% suppression on opt-out flag",
                    "triggered_count": _rule_count("customer_opt_out"),
                    "status": "ACTIVE",
                },
                {
                    "rule": "Bank Outage & Degradation",
                    "prevents": "Retries during degraded bank gateway states",
                    "threshold": "Forced WAIT when rolling failure rate > 30%",
                    "triggered_count": _rule_count("bank_outage_detected"),
                    "status": "ACTIVE",
                },
                {
                    "rule": "Merchant Amount Ceiling",
                    "prevents": "Autonomous handling of excessive transaction values",
                    "threshold": "Forced ESCALATE to human ops above ₹10,000",
                    "triggered_count": _rule_count("merchant_amount_ceiling"),
                    "status": "ACTIVE",
                },
                {
                    "rule": "Night Quiet Hours",
                    "prevents": "Customer notifications during unsociable night hours",
                    "threshold": "100% suppression between 21:00 and 08:00",
                    "triggered_count": _rule_count("night_contact_window"),
                    "status": "ACTIVE",
                },
                {
                    "rule": "Retry Attempt Limits",
                    "prevents": "Repeated retry attempts causing card issuer blocks",
                    "threshold": "Maximum 3 attempts",
                    "triggered_count": _rule_count("max_retries_exceeded"),
                    "status": "ACTIVE",
                },
                {
                    "rule": "Communication Cooldown",
                    "prevents": "Repeated customer messages in quick succession",
                    "threshold": "Minimum 2-hour spacing between contact",
                    "triggered_count": _rule_count("communication_cooldown"),
                    "status": "ACTIVE",
                },
                {
                    "rule": "Double-Charge Protection",
                    "prevents": "Duplicate recovery or double-charging captured payments",
                    "threshold": "Instant STOP if payment is CAPTURED",
                    "triggered_count": _rule_count("already_captured"),
                    "status": "ACTIVE",
                },
                {
                    "rule": "Case Expiry Horizon",
                    "prevents": "Stale recovery attempts on ancient failure events",
                    "threshold": "Automatic case closure after 48-hour window",
                    "triggered_count": _rule_count("case_expired"),
                    "status": "ACTIVE",
                },
            ]

            return {
                "total_failed_payment_value": round(eligible_revenue, 2),
                "policy_actionable_value": round(policy_actionable_value, 2),
                "policy_actionable_cases": policy_actionable_cases,
                "actionable_recovery_rate_percent": actionable_recovery_rate,
                "cohort_recovery_ratio_percent": overall_recovery_rate,
                "overall_recovery_rate_percent": overall_recovery_rate,
                "remaining_unrecovered_value": remaining_unrecovered,
                "policy_intervention_events": policy_denials,
                "revenue_at_risk": round(revenue_at_risk, 2),
                "eligible_revenue": round(eligible_revenue, 2),
                "revenue_recovered": round(revenue_recovered, 2),
                "recovery_rate_percent": actionable_recovery_rate,
                "active_cases": active_cases,
                "total_cases": total_cases,
                "recovered_cases_count": recovered_cases,
                "blocked_cases_count": policy_denials,
                "deferred_cases_count": wait_decisions,
                "deferred_cases_status_count": deferred_cases_status,
                "escalated_cases_count": escalated_actions,
                "escalated_cases_status_count": escalated_cases_status,
                "recovery_cost": round(recovery_cost, 2),
                "cost_per_rupee_recovered": cost_per_rupee,
                "cost_per_thousand_recovered": cost_per_thousand,
                "net_recovery": round(net_recovered, 2),
                "policy_denials_count": policy_denials,
                "wait_decisions_count": wait_decisions,
                "escalation_rate_percent": escalation_rate,
                "funnel": funnel,
                "action_mix": {
                    "proposed": proposed_mix,
                    "approved": approved_mix,
                },
                "policy_guardrails": policy_guardrails,
                "last_updated": datetime.now(timezone.utc).isoformat(),
            }
        finally:
            db.close()

    def get_recovery_by_failure_reason(self) -> List[Dict[str, Any]]:
        """Recovery rates segmented by failure category."""
        db = SessionLocal()
        try:
            results = db.query(
                Payment.error_code,
                func.count(RecoveryCase.id).label("total"),
                func.sum(case((RecoveryCase.status == RecoveryCaseStatus.RECOVERED, 1), else_=0)).label("recovered"),
                func.coalesce(func.sum(RecoveryCase.amount), 0).label("volume"),
                func.coalesce(func.sum(case((RecoveryCase.status == RecoveryCaseStatus.RECOVERED, RecoveryCase.amount), else_=0)), 0).label("recovered_volume"),
            ).join(Payment, RecoveryCase.payment_id == Payment.id).group_by(Payment.error_code).all()

            breakdown = []
            for r in results:
                tot = int(r.total or 0)
                rec = int(r.recovered or 0)
                rate = round(rec / tot * 100.0, 2) if tot > 0 else None
                breakdown.append({
                    "failure_reason": r.error_code or "Unknown Decline",
                    "total_cases": tot,
                    "recovered_cases": rec,
                    "recovery_rate": rate,
                    "total_amount": float(r.volume),
                    "recovered_amount": float(r.recovered_volume),
                })
            return breakdown
        finally:
            db.close()

    def get_intervention_performance(self) -> List[Dict[str, Any]]:
        """Performance metrics segmented by intervention action type."""
        db = SessionLocal()
        try:
            results = db.query(
                RecoveryAction.action_type,
                func.count(RecoveryAction.id).label("total_proposed"),
                func.sum(case((RecoveryAction.status == RecoveryActionStatus.VERIFIED, 1), else_=0)).label("verified_successes"),
                func.sum(case((RecoveryAction.status == RecoveryActionStatus.DENIED, 1), else_=0)).label("denied_by_policy"),
            ).group_by(RecoveryAction.action_type).all()

            interventions = []
            for r in results:
                tot = int(r.total_proposed or 0)
                succ = int(r.verified_successes or 0)
                den = int(r.denied_by_policy or 0)
                act_str = r.action_type.value if hasattr(r.action_type, "value") else str(r.action_type)
                interventions.append({
                    "action_type": act_str,
                    "total_proposed": tot,
                    "successful_recoveries": succ,
                    "policy_denials": den,
                    "success_rate": round(succ / tot * 100.0, 2) if tot > 0 else None,
                })
            return interventions
        finally:
            db.close()

    def get_dashboard_feed(self, range_days: Optional[int] = None) -> Dict[str, Any]:
        """
        Live DB-backed performance series, recent policy decisions, and recent cases
        for the Overview page. Zero fabricated points; empty DB returns empty arrays.
        """
        from datetime import timedelta
        from ..models.customer import Customer
        from .case_queries import search_recovery_cases

        db = SessionLocal()
        try:
            case_q = db.query(RecoveryCase)
            if range_days is not None and range_days > 0:
                cutoff = datetime.now(timezone.utc) - timedelta(days=range_days)
                case_q = case_q.filter(RecoveryCase.created_at >= cutoff)
            cases = case_q.order_by(RecoveryCase.created_at.asc(), RecoveryCase.id.asc()).all()

            case_ids = [c.id for c in cases]
            ledgers_by_case: Dict[int, RecoveryLedger] = {}
            if case_ids:
                for led in db.query(RecoveryLedger).filter(RecoveryLedger.case_id.in_(case_ids)).all():
                    ledgers_by_case[led.case_id] = led

            buckets: Dict[str, Dict[str, Any]] = {}
            for rc in cases:
                dt = rc.created_at or datetime.now(timezone.utc)
                date_key = dt.strftime("%Y-%m-%d")
                label = dt.strftime("%d %b")
                if date_key not in buckets:
                    buckets[date_key] = {
                        "date": date_key,
                        "label": label,
                        "failed_value": 0.0,
                        "recovered_value": 0.0,
                        "net_recovered": 0.0,
                        "cases_count": 0,
                    }
                b = buckets[date_key]
                b["failed_value"] = round(b["failed_value"] + float(rc.amount), 2)
                b["cases_count"] += 1
                led = ledgers_by_case.get(rc.id)
                if led:
                    b["recovered_value"] = round(b["recovered_value"] + float(led.gross_amount), 2)
                    b["net_recovered"] = round(b["net_recovered"] + float(led.net_recovered), 2)

            performance_series = [buckets[k] for k in sorted(buckets.keys())]

            # Recent AI & Policy decisions strictly from DB
            decision_rows = (
                db.query(PolicyDecision, RecoveryAction, RecoveryCase, Customer)
                .join(RecoveryAction, PolicyDecision.action_id == RecoveryAction.id)
                .join(RecoveryCase, PolicyDecision.case_id == RecoveryCase.id)
                .join(Customer, RecoveryCase.customer_id == Customer.id)
                .order_by(PolicyDecision.id.desc())
                .limit(8)
                .all()
            )
            recent_decisions = []
            for dec, act, rc, cust in decision_rows:
                recent_decisions.append({
                    "id": dec.id,
                    "case_id": rc.id,
                    "customer_name": cust.name,
                    "amount": float(rc.amount),
                    "proposed_action": act.action_type.value if hasattr(act.action_type, "value") else str(act.action_type),
                    "policy_result": dec.result.value if hasattr(dec.result, "value") else str(dec.result),
                    "rule_name": dec.rule_name,
                    "reason": dec.reason,
                    "case_status": rc.status.value if hasattr(rc.status, "value") else str(rc.status),
                    "created_at": dec.created_at.isoformat() if dec.created_at else None,
                })

            recent_cases_page = search_recovery_cases(db=db, page=1, limit=8, sort_by="created_at", sort_dir="desc")

            return {
                "range_days": range_days,
                "performance_series": performance_series,
                "recent_decisions": recent_decisions,
                "recent_cases": recent_cases_page["items"],
            }
        finally:
            db.close()


analytics_service = LiveAnalyticsService()


def get_analytics_service() -> LiveAnalyticsService:
    return analytics_service
