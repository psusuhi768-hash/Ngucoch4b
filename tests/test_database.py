import sqlite3

import pytest

from database.connection import (
    get_connection,
    init_database
)

from database.seed import seed_demo_data

# ========================================
# TEST DATABASE FIXTURE
# ========================================

@pytest.fixture
def db(tmp_path):

    db_path = tmp_path / "test_app.sqlite"

    init_database(db_path)
    seed_demo_data(db_path)

    conn = get_connection(db_path)

    try:
        yield conn

    finally:
        conn.close()

# ========================================
# DATABASE INITIALIZATION TESTS
# ========================================

def test_database_tables(db):

    rows = db.execute(
        """
        SELECT name
        FROM sqlite_master
        WHERE type = 'table'
        """
    ).fetchall()

    actual_tables = {
        row["name"] for row in rows
    }

    expected_tables = {
        "users",
        "merchant_memberships",
        "proposals",
        "proposal_approvals",
        "audit_logs",
        "merchant_consents"
    }

    assert actual_tables == expected_tables

def test_foreign_keys_enabled(db):

    result = db.execute(
        "PRAGMA foreign_keys"
    ).fetchone()

    assert result[0] == 1

def test_recursive_triggers_enabled(db):

    result = db.execute(
        "PRAGMA recursive_triggers"
    ).fetchone()

    assert result[0] == 1

def test_seed_users(db):

    count = db.execute(
        "SELECT COUNT(*) FROM users"
    ).fetchone()[0]

    assert count == 6

def test_seed_memberships(db):

    count = db.execute(
        """
        SELECT COUNT(*)
        FROM merchant_memberships
        """
    ).fetchone()[0]

    assert count == 6

def test_no_foreign_key_violations(db):

    violations = db.execute(
        "PRAGMA foreign_key_check"
    ).fetchall()

    assert violations == []

def test_invalid_membership_rejected(db):

    with pytest.raises(sqlite3.IntegrityError):

        db.execute(
            """
            INSERT INTO merchant_memberships (
                user_id,
                merchant_id,
                role
            )
            VALUES (?, ?, ?)
            """,
            (
                "NONEXISTENT_USER",
                "MCH-018",
                "OWNER"
            )
        )
        # ========================================
# AUDIT LOG SECURITY TESTS
# ========================================

def insert_sample_audit(db):

    db.execute(
        """
        INSERT INTO audit_logs (
            audit_id,
            merchant_id,
            actor_id,
            actor_role,
            event_type,
            entity_type,
            entity_id
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            "AUD-TEST-001",
            "MCH-018",
            "USR-001",
            "ACCOUNTANT",
            "TEST_EVENT",
            "ORDER",
            "ORD-00047"
        )
    )


def test_audit_insert_allowed(db):

    insert_sample_audit(db)

    row = db.execute(
        """
        SELECT *
        FROM audit_logs
        WHERE audit_id = ?
        """,
        ("AUD-TEST-001",)
    ).fetchone()

    assert row is not None
    assert row["merchant_id"] == "MCH-018"
    assert row["actor_id"] == "USR-001"


def test_audit_update_blocked(db):

    insert_sample_audit(db)

    with pytest.raises(
        sqlite3.IntegrityError,
        match="Audit logs are append-only"
    ):
        db.execute(
            """
            UPDATE audit_logs
            SET event_type = 'MODIFIED'
            WHERE audit_id = ?
            """,
            ("AUD-TEST-001",)
        )


def test_audit_delete_blocked(db):

    insert_sample_audit(db)

    with pytest.raises(
        sqlite3.IntegrityError,
        match="Audit logs are append-only"
    ):
        db.execute(
            """
            DELETE FROM audit_logs
            WHERE audit_id = ?
            """,
            ("AUD-TEST-001",)
        )


def test_audit_replace_blocked(db):

    insert_sample_audit(db)

    with pytest.raises(
        sqlite3.IntegrityError,
        match="Audit record already exists"
    ):
        db.execute(
            """
            INSERT OR REPLACE INTO audit_logs (
                audit_id,
                merchant_id,
                actor_id,
                actor_role,
                event_type,
                entity_type,
                entity_id
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "AUD-TEST-001",
                "MCH-018",
                "USR-001",
                "ACCOUNTANT",
                "FAKE_EVENT",
                "ORDER",
                "ORD-00047"
            )
        )


def test_audit_cross_merchant_blocked(db):

    with pytest.raises(sqlite3.IntegrityError):

        db.execute(
            """
            INSERT INTO audit_logs (
                audit_id,
                merchant_id,
                actor_id,
                actor_role,
                event_type,
                entity_type,
                entity_id
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "AUD-TEST-002",
                "MCH-011",
                "USR-001",
                "ACCOUNTANT",
                "TEST_EVENT",
                "ORDER",
                "ORD-00373"
            )
        )
        # ========================================
# MAKER-CHECKER TEST HELPERS
# ========================================

def create_sample_proposal(
    db,
    amount_vnd=2940,
    impacts_books=1,
    is_customer_money=0,
    action_type="TEST_ACTION",
    reason=None
):

    db.execute(
        """
        INSERT INTO proposals (
            proposal_id,
            merchant_id,
            order_id,
            action_type,
            title,
            explanation,
            amount_vnd,
            impacts_books,
            is_customer_money,
            confidence_level,
            created_by,
            reason
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            "PROP-TEST-001",
            "MCH-018",
            "ORD-TEST-001",
            action_type,
            "Sample proposal",
            "Sample explanation",
            amount_vnd,
            impacts_books,
            is_customer_money,
            "HIGH",
            "USR-001",
            reason
        )
    )
def set_proposal_status(db, status):

    db.execute(
        """
        UPDATE proposals
        SET status = ?
        WHERE proposal_id = ?
        """,
        (status, "PROP-TEST-001")
    )


def get_proposal_status(db):

    return db.execute(
        """
        SELECT status
        FROM proposals
        WHERE proposal_id = ?
        """,
        ("PROP-TEST-001",)
    ).fetchone()["status"]


def insert_approval(
    db,
    level,
    user_id,
    role,
    version=1
):

    db.execute(
        """
        INSERT INTO proposal_approvals (
            approval_id,
            proposal_id,
            merchant_id,
            proposal_version,
            approval_level,
            approver_id,
            approver_role
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            f"APR-TEST-{version}-{level}",
            "PROP-TEST-001",
            "MCH-018",
            version,
            level,
            user_id,
            role
        )
    )
    # ========================================
# MAKER-CHECKER SECURITY TESTS
# ========================================

def test_single_approval_allowed(db):

    create_sample_proposal(
        db,
        amount_vnd=500000,
        impacts_books=0
    )

    set_proposal_status(db, "PENDING_L1")

    insert_approval(
        db, 1, "USR-001", "ACCOUNTANT"
    )

    set_proposal_status(db, "APPROVED")

    assert get_proposal_status(db) == "APPROVED"


def test_approval_without_l1_blocked(db):

    create_sample_proposal(
        db,
        amount_vnd=500000,
        impacts_books=0
    )

    set_proposal_status(db, "PENDING_L1")

    with pytest.raises(
        sqlite3.IntegrityError,
        match="L1 approval is required"
    ):
        set_proposal_status(db, "APPROVED")

    assert get_proposal_status(db) == "PENDING_L1"


def test_bookkeeping_requires_l2(db):

    create_sample_proposal(
        db,
        amount_vnd=2940,
        impacts_books=1
    )

    set_proposal_status(db, "PENDING_L1")

    insert_approval(
        db, 1, "USR-001", "ACCOUNTANT"
    )

    with pytest.raises(
        sqlite3.IntegrityError,
        match="L2 approval is required"
    ):
        set_proposal_status(db, "APPROVED")

    assert get_proposal_status(db) == "PENDING_L1"


def test_high_value_requires_l2(db):

    create_sample_proposal(
        db,
        amount_vnd=1500000,
        impacts_books=0
    )

    set_proposal_status(db, "PENDING_L1")

    insert_approval(
        db, 1, "USR-001", "ACCOUNTANT"
    )

    with pytest.raises(
        sqlite3.IntegrityError,
        match="L2 approval is required"
    ):
        set_proposal_status(db, "APPROVED")

    assert get_proposal_status(db) == "PENDING_L1"


def test_two_approvals_allowed(db):

    create_sample_proposal(db)

    set_proposal_status(db, "PENDING_L1")

    insert_approval(
        db, 1, "USR-001", "ACCOUNTANT"
    )

    set_proposal_status(db, "PENDING_L2")

    insert_approval(
        db, 2, "USR-002", "OWNER"
    )

    set_proposal_status(db, "APPROVED")

    assert get_proposal_status(db) == "APPROVED"
    # ========================================
# ADVANCED MAKER-CHECKER TESTS
# ========================================

def test_same_user_cannot_approve_twice(db):

    create_sample_proposal(db)

    set_proposal_status(db, "PENDING_L1")

    insert_approval(
        db, 1, "USR-002", "OWNER"
    )

    set_proposal_status(db, "PENDING_L2")

    with pytest.raises(
        sqlite3.IntegrityError,
        match="Approval record already exists"
    ):
        insert_approval(
            db, 2, "USR-002", "OWNER"
        )

    assert get_proposal_status(db) == "PENDING_L2"


def test_accountant_cannot_fake_owner_role(db):

    create_sample_proposal(db)

    set_proposal_status(db, "PENDING_L1")

    insert_approval(
        db, 1, "USR-002", "OWNER"
    )

    set_proposal_status(db, "PENDING_L2")

    with pytest.raises(
        sqlite3.IntegrityError,
        match="Invalid approver membership or role"
    ):
        insert_approval(
            db, 2, "USR-001", "OWNER"
        )


def test_cross_merchant_approval_blocked(db):

    create_sample_proposal(db)

    set_proposal_status(db, "PENDING_L1")

    with pytest.raises(
        sqlite3.IntegrityError,
        match="Invalid approver membership or role"
    ):
        insert_approval(
            db, 1, "USR-005", "OWNER"
        )


def test_pending_l2_without_l1_blocked(db):

    create_sample_proposal(db)

    set_proposal_status(db, "PENDING_L1")

    with pytest.raises(
        sqlite3.IntegrityError,
        match="L1 approval is required before entering PENDING_L2"
    ):
        set_proposal_status(db, "PENDING_L2")

    assert get_proposal_status(db) == "PENDING_L1"


def test_exactly_one_million_requires_only_l1(db):

    create_sample_proposal(
        db,
        amount_vnd=1000000,
        impacts_books=0
    )

    set_proposal_status(db, "PENDING_L1")

    insert_approval(
        db, 1, "USR-001", "ACCOUNTANT"
    )

    set_proposal_status(db, "APPROVED")

    assert get_proposal_status(db) == "APPROVED"


def test_negative_high_value_requires_l2(db):

    create_sample_proposal(
        db,
        amount_vnd=-1000001,
        impacts_books=0
    )

    set_proposal_status(db, "PENDING_L1")

    insert_approval(
        db, 1, "USR-001", "ACCOUNTANT"
    )

    with pytest.raises(
        sqlite3.IntegrityError,
        match="L2 approval is required"
    ):
        set_proposal_status(db, "APPROVED")

    assert get_proposal_status(db) == "PENDING_L1"


def test_inactive_user_cannot_approve(db):

    create_sample_proposal(db)

    set_proposal_status(db, "PENDING_L1")

    db.execute(
        """
        UPDATE users
        SET is_active = 0
        WHERE user_id = ?
        """,
        ("USR-002",)
    )

    with pytest.raises(
        sqlite3.IntegrityError,
        match="Invalid approver membership or role"
    ):
        insert_approval(
            db, 1, "USR-002", "OWNER"
        )
        # ========================================
# PROPOSAL STATE TRANSITION TESTS
# ========================================

def test_proposal_default_state(db):

    create_sample_proposal(db)

    row = db.execute(
        """
        SELECT status, proposal_version
        FROM proposals
        WHERE proposal_id = ?
        """,
        ("PROP-TEST-001",)
    ).fetchone()

    assert row["status"] == "PROPOSED"
    assert row["proposal_version"] == 1


def test_proposed_to_pending_l1_allowed(db):

    create_sample_proposal(db)

    set_proposal_status(db, "PENDING_L1")

    assert get_proposal_status(db) == "PENDING_L1"


def test_proposed_to_approved_blocked(db):

    create_sample_proposal(db)

    with pytest.raises(sqlite3.IntegrityError):

        set_proposal_status(db, "APPROVED")

    assert get_proposal_status(db) == "PROPOSED"


def test_proposed_to_executed_blocked(db):

    create_sample_proposal(db)

    with pytest.raises(
        sqlite3.IntegrityError,
        match="Invalid proposal state transition"
    ):
        db.execute(
            """
            UPDATE proposals
            SET status = 'EXECUTED',
                executed_by = 'USR-001',
                executed_at = CURRENT_TIMESTAMP,
                external_ref = 'EXT-TEST-001'
            WHERE proposal_id = ?
            """,
            ("PROP-TEST-001",)
        )

    assert get_proposal_status(db) == "PROPOSED"


def test_approved_to_executed_allowed(db):

    create_sample_proposal(
        db,
        amount_vnd=500000,
        impacts_books=0
    )

    set_proposal_status(db, "PENDING_L1")

    insert_approval(
        db, 1, "USR-001", "ACCOUNTANT"
    )

    set_proposal_status(db, "APPROVED")

    db.execute(
        """
        UPDATE proposals
        SET status = 'EXECUTED',
            executed_by = 'USR-001',
            executed_at = CURRENT_TIMESTAMP,
            external_ref = 'EXT-TEST-001'
        WHERE proposal_id = ?
        """,
        ("PROP-TEST-001",)
    )

    assert get_proposal_status(db) == "EXECUTED"


def test_execution_without_reference_blocked(db):

    create_sample_proposal(
        db,
        amount_vnd=500000,
        impacts_books=0
    )

    set_proposal_status(db, "PENDING_L1")

    insert_approval(
        db, 1, "USR-001", "ACCOUNTANT"
    )

    set_proposal_status(db, "APPROVED")

    with pytest.raises(sqlite3.IntegrityError):

        db.execute(
            """
            UPDATE proposals
            SET status = 'EXECUTED',
                executed_by = 'USR-001',
                executed_at = CURRENT_TIMESTAMP
            WHERE proposal_id = ?
            """,
            ("PROP-TEST-001",)
        )

    assert get_proposal_status(db) == "APPROVED"
    # ========================================
# PROPOSAL VERSION AND CONTENT TESTS
# ========================================

def test_revision_increments_version(db):

    create_sample_proposal(db)

    set_proposal_status(db, "PENDING_L1")

    db.execute(
        """
        UPDATE proposals
        SET status = 'PROPOSED',
            proposal_version = 2,
            reason = 'Review required'
        WHERE proposal_id = ?
        """,
        ("PROP-TEST-001",)
    )

    row = db.execute(
        "SELECT status, proposal_version FROM proposals"
    ).fetchone()

    assert row["status"] == "PROPOSED"
    assert row["proposal_version"] == 2


def test_revision_without_new_version_blocked(db):

    create_sample_proposal(db)

    set_proposal_status(db, "PENDING_L1")

    with pytest.raises(
        sqlite3.IntegrityError,
        match="Revision must increment proposal version by 1"
    ):
        db.execute(
            """
            UPDATE proposals
            SET status = 'PROPOSED',
                reason = 'Review required'
            WHERE proposal_id = ?
            """,
            ("PROP-TEST-001",)
        )


def test_old_approval_invalid_after_revision(db):

    create_sample_proposal(db)

    set_proposal_status(db, "PENDING_L1")

    insert_approval(
        db, 1, "USR-001", "ACCOUNTANT"
    )

    set_proposal_status(db, "PENDING_L2")

    db.execute(
        """
        UPDATE proposals
        SET status = 'PROPOSED',
            proposal_version = 2,
            amount_vnd = 5000,
            reason = 'Updated accounting evidence'
        WHERE proposal_id = ?
        """,
        ("PROP-TEST-001",)
    )

    set_proposal_status(db, "PENDING_L1")

    with pytest.raises(
        sqlite3.IntegrityError,
        match="L1 approval is required"
    ):
        set_proposal_status(db, "APPROVED")

    old_approval = db.execute(
        """
        SELECT COUNT(*)
        FROM proposal_approvals
        WHERE proposal_version = 1
        """
    ).fetchone()[0]

    assert old_approval == 1
    assert get_proposal_status(db) == "PENDING_L1"


def test_approved_amount_cannot_be_changed(db):

    create_sample_proposal(
        db,
        amount_vnd=500000,
        impacts_books=0
    )

    set_proposal_status(db, "PENDING_L1")

    insert_approval(
        db, 1, "USR-001", "ACCOUNTANT"
    )

    set_proposal_status(db, "APPROVED")

    with pytest.raises(
        sqlite3.IntegrityError,
        match="Proposal content can only change during revision"
    ):
        db.execute(
            """
            UPDATE proposals
            SET amount_vnd = 900000
            WHERE proposal_id = ?
            """,
            ("PROP-TEST-001",)
        )

    amount = db.execute(
        "SELECT amount_vnd FROM proposals"
    ).fetchone()[0]

    assert amount == 500000


def test_pending_proposal_content_change_blocked(db):

    create_sample_proposal(db)

    set_proposal_status(db, "PENDING_L1")

    with pytest.raises(
        sqlite3.IntegrityError,
        match="Proposal content can only change during revision"
    ):
        db.execute(
            """
            UPDATE proposals
            SET impacts_books = 0
            WHERE proposal_id = ?
            """,
            ("PROP-TEST-001",)
        )


def test_proposal_merchant_change_blocked(db):

    create_sample_proposal(db)

    with pytest.raises(
        sqlite3.IntegrityError,
        match="Proposal identity cannot be changed"
    ):
        db.execute(
            """
            UPDATE proposals
            SET merchant_id = 'MCH-011'
            WHERE proposal_id = ?
            """,
            ("PROP-TEST-001",)
        )


def test_proposal_delete_blocked(db):

    create_sample_proposal(db)

    with pytest.raises(
        sqlite3.IntegrityError,
        match="Proposal cannot be deleted"
    ):
        db.execute(
            """
            DELETE FROM proposals
            WHERE proposal_id = ?
            """,
            ("PROP-TEST-001",)
        )


def test_draft_content_edit_allowed(db):

    create_sample_proposal(db)

    db.execute(
        """
        UPDATE proposals
        SET amount_vnd = 6000,
            explanation = 'Updated draft explanation',
            proposal_version = 2
        WHERE proposal_id = ?
        """,
        ("PROP-TEST-001",)
    )

    row = db.execute(
        """
        SELECT amount_vnd, proposal_version, status
        FROM proposals
        """
    ).fetchone()

    assert row["amount_vnd"] == 6000
    assert row["proposal_version"] == 2
    assert row["status"] == "PROPOSED"
    # ========================================
# MANDATORY REASON TESTS
# ========================================

def test_reject_without_reason_blocked(db):

    create_sample_proposal(db)

    set_proposal_status(db, "PENDING_L1")

    with pytest.raises(
        sqlite3.IntegrityError,
        match="A reason is required for this action"
    ):
        set_proposal_status(db, "REJECTED")

    assert get_proposal_status(db) == "PENDING_L1"


def test_reject_with_reason_allowed(db):

    create_sample_proposal(db)

    set_proposal_status(db, "PENDING_L1")

    db.execute(
        """
        UPDATE proposals
        SET status = 'REJECTED',
            reason = 'Evidence is not sufficient'
        WHERE proposal_id = ?
        """,
        ("PROP-TEST-001",)
    )

    assert get_proposal_status(db) == "REJECTED"


def test_revision_without_reason_blocked(db):

    create_sample_proposal(db)

    set_proposal_status(db, "PENDING_L1")

    with pytest.raises(
        sqlite3.IntegrityError,
        match="A reason is required for this action"
    ):
        db.execute(
            """
            UPDATE proposals
            SET status = 'PROPOSED',
                proposal_version = 2
            WHERE proposal_id = ?
            """,
            ("PROP-TEST-001",)
        )


# ========================================
# MANUAL NO-ACTION TESTS
# ========================================

def test_no_action_without_approval_blocked(db):

    create_sample_proposal(
        db,
        amount_vnd=500000,
        impacts_books=0,
        action_type="MARK_NO_ACTION",
        reason="Reviewed by merchant"
    )

    set_proposal_status(db, "PENDING_L1")

    with pytest.raises(
        sqlite3.IntegrityError,
        match="L1 approval is required to close without action"
    ):
        set_proposal_status(db, "CLOSED_NO_ACTION")


def test_customer_money_no_action_requires_l2(db):

    create_sample_proposal(
        db,
        amount_vnd=931000,
        impacts_books=0,
        is_customer_money=1,
        action_type="MARK_NO_ACTION",
        reason="Manual review completed"
    )

    set_proposal_status(db, "PENDING_L1")
    insert_approval(db, 1, "USR-001", "ACCOUNTANT")

    with pytest.raises(
        sqlite3.IntegrityError,
        match="L2 approval is required to close without action"
    ):
        set_proposal_status(db, "CLOSED_NO_ACTION")

    assert get_proposal_status(db) == "PENDING_L1"


def test_customer_money_no_action_with_l2_allowed(db):

    create_sample_proposal(
        db,
        amount_vnd=931000,
        impacts_books=0,
        is_customer_money=1,
        action_type="MARK_NO_ACTION",
        reason="Both reviewers confirmed closure"
    )

    set_proposal_status(db, "PENDING_L1")
    insert_approval(db, 1, "USR-001", "ACCOUNTANT")

    set_proposal_status(db, "PENDING_L2")
    insert_approval(db, 2, "USR-002", "OWNER")

    set_proposal_status(db, "CLOSED_NO_ACTION")

    assert get_proposal_status(db) == "CLOSED_NO_ACTION"
    # ========================================
# CONSENT TEST HELPERS
# ========================================

def create_sample_consent(
    db,
    user_id="USR-002",
    merchant_id="MCH-018"
):

    db.execute(
        """
        INSERT INTO merchant_consents (
            consent_id,
            merchant_id,
            consented_by,
            role,
            timestamp,
            consent_purpose,
            consent_text_version,
            data_scope,
            expiry
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            "CONSENT-TEST-001",
            merchant_id,
            user_id,
            "OWNER",
            "2026-12-11 10:00:00",
            "Financing eligibility assessment",
            "v1.0",
            "VERIFIED_REVENUE",
            "2027-12-11 10:00:00"
        )
    )


def withdraw_sample_consent(
    db,
    user_id="USR-002"
):

    db.execute(
        """
        UPDATE merchant_consents
        SET status = 'WITHDRAWN',
            withdrawn_by = ?,
            withdrawn_at = '2026-12-12 10:00:00'
        WHERE consent_id = ?
        """,
        (user_id, "CONSENT-TEST-001")
    )


def get_consent_status(db):

    return db.execute(
        """
        SELECT status
        FROM merchant_consents
        WHERE consent_id = ?
        """,
        ("CONSENT-TEST-001",)
    ).fetchone()["status"]
    # ========================================
# CONSENT SECURITY TESTS
# ========================================

def test_owner_can_grant_consent(db):

    create_sample_consent(db)

    assert get_consent_status(db) == "GRANTED"


def test_accountant_cannot_grant_consent(db):

    with pytest.raises(
        sqlite3.IntegrityError,
        match="Only an active Owner can grant consent"
    ):
        create_sample_consent(
            db,
            user_id="USR-001"
        )


def test_cross_merchant_consent_blocked(db):

    with pytest.raises(
        sqlite3.IntegrityError,
        match="Only an active Owner can grant consent"
    ):
        create_sample_consent(
            db,
            user_id="USR-005",
            merchant_id="MCH-018"
        )


def test_owner_can_withdraw_consent(db):

    create_sample_consent(db)

    withdraw_sample_consent(db)

    assert get_consent_status(db) == "WITHDRAWN"


def test_accountant_cannot_withdraw_consent(db):

    create_sample_consent(db)

    with pytest.raises(
        sqlite3.IntegrityError,
        match="Only an active Owner can withdraw consent"
    ):
        withdraw_sample_consent(
            db,
            user_id="USR-001"
        )

    assert get_consent_status(db) == "GRANTED"


def test_cross_merchant_withdraw_blocked(db):

    create_sample_consent(db)

    with pytest.raises(
        sqlite3.IntegrityError,
        match="Only an active Owner can withdraw consent"
    ):
        withdraw_sample_consent(
            db,
            user_id="USR-005"
        )


def test_withdrawn_consent_cannot_be_reactivated(db):

    create_sample_consent(db)

    withdraw_sample_consent(db)

    with pytest.raises(
        sqlite3.IntegrityError,
        match="Invalid consent state transition"
    ):
        db.execute(
            """
            UPDATE merchant_consents
            SET status = 'GRANTED',
                withdrawn_by = NULL,
                withdrawn_at = NULL
            WHERE consent_id = ?
            """,
            ("CONSENT-TEST-001",)
        )

    assert get_consent_status(db) == "WITHDRAWN"


def test_consent_expiry_cannot_be_modified(db):

    create_sample_consent(db)

    with pytest.raises(
        sqlite3.IntegrityError,
        match="Original consent information cannot be changed"
    ):
        db.execute(
            """
            UPDATE merchant_consents
            SET expiry = '2030-12-11 10:00:00'
            WHERE consent_id = ?
            """,
            ("CONSENT-TEST-001",)
        )


def test_consent_scope_cannot_be_modified(db):

    create_sample_consent(db)

    with pytest.raises(
        sqlite3.IntegrityError,
        match="Original consent information cannot be changed"
    ):
        db.execute(
            """
            UPDATE merchant_consents
            SET data_scope = 'ALL_MERCHANT_DATA'
            WHERE consent_id = ?
            """,
            ("CONSENT-TEST-001",)
        )


def test_consent_delete_blocked(db):

    create_sample_consent(db)

    with pytest.raises(
        sqlite3.IntegrityError,
        match="Consent history cannot be deleted"
    ):
        db.execute(
            """
            DELETE FROM merchant_consents
            WHERE consent_id = ?
            """,
            ("CONSENT-TEST-001",)
        )
        # ========================================
# ADDITIONAL SECURITY EDGE CASES
# ========================================

def test_approval_update_blocked(db):

    create_sample_proposal(db)
    set_proposal_status(db, "PENDING_L1")
    insert_approval(db, 1, "USR-001", "ACCOUNTANT")

    with pytest.raises(sqlite3.IntegrityError):
        db.execute(
            """
            UPDATE proposal_approvals
            SET approver_id = 'USR-002',
                approver_role = 'OWNER'
            """
        )


def test_approval_delete_blocked(db):

    create_sample_proposal(db)
    set_proposal_status(db, "PENDING_L1")
    insert_approval(db, 1, "USR-001", "ACCOUNTANT")

    with pytest.raises(sqlite3.IntegrityError):
        db.execute("DELETE FROM proposal_approvals")


def test_approval_replace_blocked(db):

    create_sample_proposal(db)
    set_proposal_status(db, "PENDING_L1")
    insert_approval(db, 1, "USR-001", "ACCOUNTANT")

    with pytest.raises(sqlite3.IntegrityError):
        db.execute(
            """
            INSERT OR REPLACE INTO proposal_approvals
            SELECT *
            FROM proposal_approvals
            """
        )


def test_proposal_replace_blocked(db):

    create_sample_proposal(db)

    with pytest.raises(sqlite3.IntegrityError):
        db.execute(
            """
            INSERT OR REPLACE INTO proposals
            SELECT *
            FROM proposals
            """
        )


def test_consent_replace_blocked(db):

    create_sample_consent(db)

    with pytest.raises(sqlite3.IntegrityError):
        db.execute(
            """
            INSERT OR REPLACE INTO merchant_consents
            SELECT *
            FROM merchant_consents
            """
        )


def test_old_version_approval_insert_blocked(db):

    create_sample_proposal(db)
    set_proposal_status(db, "PENDING_L1")

    db.execute(
        """
        UPDATE proposals
        SET status = 'PROPOSED',
            proposal_version = 2,
            reason = 'Evidence updated'
        """
    )

    set_proposal_status(db, "PENDING_L1")

    with pytest.raises(sqlite3.IntegrityError):
        insert_approval(
            db, 1, "USR-001", "ACCOUNTANT",
            version=1
        )


def test_inactive_membership_cannot_approve(db):

    create_sample_proposal(db)
    set_proposal_status(db, "PENDING_L1")

    db.execute(
        """
        UPDATE merchant_memberships
        SET is_active = 0
        WHERE user_id = 'USR-002'
          AND merchant_id = 'MCH-018'
        """
    )

    with pytest.raises(sqlite3.IntegrityError):
        insert_approval(
            db, 1, "USR-002", "OWNER"
        )


def test_blank_rejection_reason_blocked(db):

    create_sample_proposal(db)
    set_proposal_status(db, "PENDING_L1")

    with pytest.raises(sqlite3.IntegrityError):
        db.execute(
            """
            UPDATE proposals
            SET status = 'REJECTED',
                reason = '   '
            """
        )
        # ========================================
# SECURITY HARDENING TESTS
# ========================================

def test_draft_edit_without_version_blocked(db):

    create_sample_proposal(db)

    with pytest.raises(sqlite3.IntegrityError):
        db.execute(
            """
            UPDATE proposals
            SET amount_vnd = 8000
            """
        )


def test_arbitrary_version_increment_blocked(db):

    create_sample_proposal(db)

    with pytest.raises(sqlite3.IntegrityError):
        db.execute(
            """
            UPDATE proposals
            SET proposal_version = 5
            """
        )


def test_action_approval_cannot_close_no_action(db):

    create_sample_proposal(
        db,
        amount_vnd=500000,
        impacts_books=0
    )

    set_proposal_status(db, "PENDING_L1")
    insert_approval(db, 1, "USR-001", "ACCOUNTANT")

    with pytest.raises(
        sqlite3.IntegrityError,
        match="Approval purpose does not allow"
    ):
        db.execute(
            """
            UPDATE proposals
            SET status = 'CLOSED_NO_ACTION',
                reason = 'Close instead of execution'
            """
        )


def test_no_action_without_reason_cannot_submit(db):

    create_sample_proposal(
        db,
        action_type="MARK_NO_ACTION"
    )

    with pytest.raises(sqlite3.IntegrityError):
        set_proposal_status(db, "PENDING_L1")


def test_no_action_reason_change_blocked(db):

    create_sample_proposal(
        db,
        action_type="MARK_NO_ACTION",
        reason="Original closure reason"
    )

    set_proposal_status(db, "PENDING_L1")
    insert_approval(db, 1, "USR-001", "ACCOUNTANT")

    with pytest.raises(sqlite3.IntegrityError):
        db.execute(
            """
            UPDATE proposals
            SET reason = 'Different closure reason'
            """
        )


def test_no_action_cannot_enter_approved(db):

    create_sample_proposal(
        db,
        amount_vnd=500000,
        impacts_books=0,
        action_type="MARK_NO_ACTION",
        reason="No further action required"
    )

    set_proposal_status(db, "PENDING_L1")
    insert_approval(db, 1, "USR-001", "ACCOUNTANT")

    with pytest.raises(sqlite3.IntegrityError):
        set_proposal_status(db, "APPROVED")


def test_execution_metadata_before_approval_blocked(db):

    create_sample_proposal(db)

    with pytest.raises(sqlite3.IntegrityError):
        db.execute(
            """
            UPDATE proposals
            SET external_ref = 'FAKE-REF'
            """
        )


def test_execution_history_cannot_be_modified(db):

    create_sample_proposal(
        db,
        amount_vnd=500000,
        impacts_books=0
    )

    set_proposal_status(db, "PENDING_L1")
    insert_approval(db, 1, "USR-001", "ACCOUNTANT")
    set_proposal_status(db, "APPROVED")

    db.execute(
        """
        UPDATE proposals
        SET status = 'EXECUTED',
            executed_by = 'USR-001',
            executed_at = CURRENT_TIMESTAMP,
            external_ref = 'EXT-001'
        """
    )

    with pytest.raises(sqlite3.IntegrityError):
        db.execute(
            """
            UPDATE proposals
            SET external_ref = 'MODIFIED-REF'
            """
        )


def test_audit_role_spoofing_blocked(db):

    with pytest.raises(
        sqlite3.IntegrityError,
        match="Invalid audit actor membership or role"
    ):
        db.execute(
            """
            INSERT INTO audit_logs (
                audit_id,
                merchant_id,
                actor_id,
                actor_role,
                event_type,
                entity_type,
                entity_id
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "AUD-FAKE-001",
                "MCH-018",
                "USR-001",
                "OWNER",
                "TEST_EVENT",
                "ORDER",
                "ORD-TEST-001"
            )
        )


def test_low_confidence_cannot_be_approved(db):

    create_sample_proposal(
        db,
        amount_vnd=500000,
        impacts_books=0
    )

    db.execute(
        """
        UPDATE proposals
        SET confidence_level = 'LOW',
            insufficient_data = 1,
            proposal_version = 2
        """
    )

    set_proposal_status(db, "PENDING_L1")

    with pytest.raises(sqlite3.IntegrityError):
        insert_approval(
            db, 1, "USR-001", "ACCOUNTANT",
            version=2
        )

    with pytest.raises(sqlite3.IntegrityError):
        set_proposal_status(db, "APPROVED")


def test_invalid_consent_expiry_blocked(db):

    with pytest.raises(sqlite3.IntegrityError):
        db.execute(
            """
            INSERT INTO merchant_consents (
                consent_id,
                merchant_id,
                consented_by,
                role,
                timestamp,
                consent_purpose,
                consent_text_version,
                data_scope,
                expiry
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "CONSENT-INVALID-001",
                "MCH-018",
                "USR-002",
                "OWNER",
                "2026-12-11 10:00:00",
                "Financing eligibility assessment",
                "v1.0",
                "VERIFIED_REVENUE",
                "2026-12-10 10:00:00"
            )
        )


def test_second_owner_can_grant_new_consent(db):

    create_sample_consent(db)
    withdraw_sample_consent(db)

    db.execute(
        """
        INSERT INTO merchant_consents (
            consent_id,
            merchant_id,
            consented_by,
            role,
            timestamp,
            consent_purpose,
            consent_text_version,
            data_scope,
            expiry
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            "CONSENT-TEST-002",
            "MCH-018",
            "USR-003",
            "OWNER",
            "2026-12-13 10:00:00",
            "Financing eligibility assessment",
            "v1.0",
            "VERIFIED_REVENUE",
            "2027-12-13 10:00:00"
        )
    )

    rows = db.execute(
        """
        SELECT status
        FROM merchant_consents
        ORDER BY consent_id
        """
    ).fetchall()

    assert [row["status"] for row in rows] == [
        "WITHDRAWN",
        "GRANTED"
    ]