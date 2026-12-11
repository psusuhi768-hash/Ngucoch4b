PRAGMA foreign_keys = ON;

-- ========================================
-- 1. USERS
-- ========================================

CREATE TABLE IF NOT EXISTS users (
    user_id TEXT PRIMARY KEY,
    username TEXT NOT NULL UNIQUE,
    display_name TEXT NOT NULL,

    is_active INTEGER NOT NULL DEFAULT 1
        CHECK (is_active IN (0, 1)),

    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);


-- ========================================
-- 2. MERCHANT MEMBERSHIPS
-- ========================================

CREATE TABLE IF NOT EXISTS merchant_memberships (
    user_id TEXT NOT NULL,
    merchant_id TEXT NOT NULL,

    role TEXT NOT NULL
        CHECK (role IN ('OWNER', 'ACCOUNTANT')),

    is_active INTEGER NOT NULL DEFAULT 1
        CHECK (is_active IN (0, 1)),

    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,

    PRIMARY KEY (user_id, merchant_id),

    FOREIGN KEY (user_id)
        REFERENCES users(user_id)
        ON DELETE RESTRICT
);


CREATE INDEX IF NOT EXISTS idx_memberships_merchant
ON merchant_memberships(merchant_id);
-- ========================================
-- 3. PROPOSALS
-- ========================================

CREATE TABLE IF NOT EXISTS proposals (
    proposal_id TEXT PRIMARY KEY NOT NULL,
    merchant_id TEXT NOT NULL,
    order_id TEXT NOT NULL,

    action_type TEXT NOT NULL,
    title TEXT NOT NULL,
    explanation TEXT NOT NULL,

    amount_vnd INTEGER NOT NULL
        CHECK (typeof(amount_vnd) = 'integer'),

    impacts_books INTEGER NOT NULL DEFAULT 0
        CHECK (impacts_books IN (0, 1)),

    is_customer_money INTEGER NOT NULL DEFAULT 0
        CHECK (is_customer_money IN (0, 1)),

    confidence_level TEXT NOT NULL
        CHECK (confidence_level IN (
            'HIGH', 'MEDIUM', 'LOW'
        )),

    insufficient_data INTEGER NOT NULL DEFAULT 0
        CHECK (insufficient_data IN (0, 1)),

    status TEXT NOT NULL DEFAULT 'PROPOSED'
        CHECK (status IN (
            'PROPOSED',
            'PENDING_L1',
            'PENDING_L2',
            'APPROVED',
            'REJECTED',
            'EXECUTED',
            'CLOSED_NO_ACTION'
        )),

    proposal_version INTEGER NOT NULL DEFAULT 1
        CHECK (
            typeof(proposal_version) = 'integer'
            AND proposal_version >= 1
        ),

    created_by TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,

    reason TEXT,

    executed_by TEXT,
    executed_at TEXT,
    external_ref TEXT,

    UNIQUE (proposal_id, merchant_id),

    FOREIGN KEY (created_by, merchant_id)
        REFERENCES merchant_memberships(user_id, merchant_id),

    FOREIGN KEY (executed_by, merchant_id)
        REFERENCES merchant_memberships(user_id, merchant_id),

    CHECK (
        confidence_level != 'LOW'
        OR insufficient_data = 1
    ),

    CHECK (
        insufficient_data = 0
        OR status NOT IN (
            'PENDING_L2',
            'APPROVED',
            'EXECUTED',
            'CLOSED_NO_ACTION'
        )
    ),

    CHECK (
        status != 'EXECUTED'
        OR (
            executed_by IS NOT NULL
            AND executed_at IS NOT NULL
            AND external_ref IS NOT NULL
            AND length(trim(external_ref)) > 0
        )
    )
);


CREATE INDEX IF NOT EXISTS idx_proposals_merchant
ON proposals(merchant_id);

CREATE INDEX IF NOT EXISTS idx_proposals_order
ON proposals(merchant_id, order_id);

CREATE INDEX IF NOT EXISTS idx_proposals_status
ON proposals(merchant_id, status);-- ========================================
-- 4. PROPOSAL APPROVALS
-- ========================================

CREATE TABLE IF NOT EXISTS proposal_approvals (
    approval_id TEXT PRIMARY KEY NOT NULL,

    proposal_id TEXT NOT NULL,
    merchant_id TEXT NOT NULL,

    proposal_version INTEGER NOT NULL
        CHECK (
            typeof(proposal_version) = 'integer'
            AND proposal_version >= 1
        ),

    approval_level INTEGER NOT NULL
        CHECK (approval_level IN (1, 2)),

    approver_id TEXT NOT NULL,

    approver_role TEXT NOT NULL
        CHECK (approver_role IN (
            'OWNER',
            'ACCOUNTANT'
        )),

    approved_at TEXT NOT NULL
        DEFAULT CURRENT_TIMESTAMP,

    UNIQUE (
        proposal_id,
        proposal_version,
        approval_level
    ),

    UNIQUE (
        proposal_id,
        proposal_version,
        approver_id
    ),

    FOREIGN KEY (proposal_id, merchant_id)
        REFERENCES proposals(proposal_id, merchant_id)
        ON DELETE RESTRICT,

    FOREIGN KEY (approver_id, merchant_id)
        REFERENCES merchant_memberships(user_id, merchant_id)
        ON DELETE RESTRICT,

    CHECK (
        approval_level != 2
        OR approver_role = 'OWNER'
    )
);


CREATE INDEX IF NOT EXISTS idx_approvals_proposal
ON proposal_approvals(
    merchant_id,
    proposal_id,
    proposal_version
);
-- ========================================
-- 5. AUDIT LOGS
-- ========================================

CREATE TABLE IF NOT EXISTS audit_logs (
    audit_id TEXT PRIMARY KEY NOT NULL,
    merchant_id TEXT NOT NULL,

    actor_id TEXT,
    actor_role TEXT NOT NULL
        CHECK (actor_role IN (
            'OWNER',
            'ACCOUNTANT',
            'SYSTEM'
        )),

    event_type TEXT NOT NULL,

    entity_type TEXT NOT NULL,
    entity_id TEXT NOT NULL,

    proposal_id TEXT,

    proposal_version INTEGER
        CHECK (
            proposal_version IS NULL
            OR (
                typeof(proposal_version) = 'integer'
                AND proposal_version >= 1
            )
        ),

    old_status TEXT,
    new_status TEXT,

    linked_source_ids TEXT NOT NULL DEFAULT '[]',

    reason TEXT,

    created_at TEXT NOT NULL
        DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (actor_id, merchant_id)
        REFERENCES merchant_memberships(user_id, merchant_id)
        ON DELETE RESTRICT,

    FOREIGN KEY (proposal_id, merchant_id)
        REFERENCES proposals(proposal_id, merchant_id)
        ON DELETE RESTRICT,

    CHECK (
        (actor_role = 'SYSTEM' AND actor_id IS NULL)
        OR
        (actor_role != 'SYSTEM' AND actor_id IS NOT NULL)
    )
);


CREATE INDEX IF NOT EXISTS idx_audit_merchant
ON audit_logs(merchant_id, created_at);


CREATE INDEX IF NOT EXISTS idx_audit_proposal
ON audit_logs(merchant_id, proposal_id);


-- Block UPDATE

CREATE TRIGGER IF NOT EXISTS trg_audit_no_update
BEFORE UPDATE ON audit_logs
BEGIN
    SELECT RAISE(
        ABORT,
        'Audit logs are append-only'
    );
END;


-- Block DELETE

CREATE TRIGGER IF NOT EXISTS trg_audit_no_delete
BEFORE DELETE ON audit_logs
BEGIN
    SELECT RAISE(
        ABORT,
        'Audit logs are append-only'
    );
END;


-- Block replacement of an existing audit record

CREATE TRIGGER IF NOT EXISTS trg_audit_no_replace
BEFORE INSERT ON audit_logs
WHEN EXISTS (
    SELECT 1
    FROM audit_logs
    WHERE audit_id = NEW.audit_id
)
BEGIN
    SELECT RAISE(
        ABORT,
        'Audit record already exists'
    );
END;
-- ========================================
-- 6. MERCHANT CONSENTS
-- ========================================

CREATE TABLE IF NOT EXISTS merchant_consents (
    consent_id TEXT PRIMARY KEY NOT NULL,
    merchant_id TEXT NOT NULL,

    consented_by TEXT NOT NULL,

    role TEXT NOT NULL
        CHECK (role = 'OWNER'),

    timestamp TEXT NOT NULL
        DEFAULT CURRENT_TIMESTAMP,

    consent_purpose TEXT NOT NULL
        CHECK (length(trim(consent_purpose)) > 0),

    consent_text_version TEXT NOT NULL,

    data_scope TEXT NOT NULL,

    expiry TEXT NOT NULL,

    status TEXT NOT NULL DEFAULT 'GRANTED'
        CHECK (status IN (
            'GRANTED',
            'WITHDRAWN'
        )),

    withdrawn_by TEXT,
    withdrawn_at TEXT,

    FOREIGN KEY (consented_by, merchant_id)
        REFERENCES merchant_memberships(user_id, merchant_id)
        ON DELETE RESTRICT,

    FOREIGN KEY (withdrawn_by, merchant_id)
        REFERENCES merchant_memberships(user_id, merchant_id)
        ON DELETE RESTRICT,

    CHECK (
        julianday(expiry) IS NOT NULL
        AND julianday(timestamp) IS NOT NULL
        AND julianday(expiry) > julianday(timestamp)
    ),

    CHECK (
        (
            status = 'GRANTED'
            AND withdrawn_by IS NULL
            AND withdrawn_at IS NULL
        )
        OR
        (
            status = 'WITHDRAWN'
            AND withdrawn_by IS NOT NULL
            AND withdrawn_at IS NOT NULL
            AND julianday(withdrawn_at) IS NOT NULL
            AND julianday(withdrawn_at) >= julianday(timestamp)
        )
    )
);


CREATE INDEX IF NOT EXISTS idx_consents_merchant
ON merchant_consents(merchant_id);


CREATE INDEX IF NOT EXISTS idx_consents_status
ON merchant_consents(merchant_id, status, expiry);
-- ========================================
-- 7. SECURITY TRIGGERS
-- ========================================

-- Validate approval before inserting

CREATE TRIGGER IF NOT EXISTS trg_validate_approval
BEFORE INSERT ON proposal_approvals
BEGIN

    -- 1. Check actual user role and membership

    SELECT RAISE(
        ABORT,
        'Invalid approver membership or role'
    )
    WHERE NOT EXISTS (
        SELECT 1
        FROM merchant_memberships m
        JOIN users u
            ON u.user_id = m.user_id
        WHERE m.user_id = NEW.approver_id
          AND m.merchant_id = NEW.merchant_id
          AND m.role = NEW.approver_role
          AND m.is_active = 1
          AND u.is_active = 1
    );


    -- 2. Check current proposal version and status

    SELECT RAISE(
        ABORT,
        'Invalid proposal version or status'
    )
    WHERE NOT EXISTS (
        SELECT 1
        FROM proposals p
        WHERE p.proposal_id = NEW.proposal_id
          AND p.merchant_id = NEW.merchant_id
          AND p.proposal_version = NEW.proposal_version
          AND p.insufficient_data = 0
          AND (
              (
                  NEW.approval_level = 1
                  AND p.status = 'PENDING_L1'
              )
              OR
              (
                  NEW.approval_level = 2
                  AND p.status = 'PENDING_L2'
              )
          )
    );


    -- 3. L2 requires an existing L1 approval

    SELECT RAISE(
        ABORT,
        'L1 approval is required before L2'
    )
    WHERE NEW.approval_level = 2
      AND NOT EXISTS (
          SELECT 1
          FROM proposal_approvals a
          WHERE a.proposal_id = NEW.proposal_id
            AND a.merchant_id = NEW.merchant_id
            AND a.proposal_version = NEW.proposal_version
            AND a.approval_level = 1
      );

END;
-- ========================================
-- PROTECT APPROVAL HISTORY
-- ========================================

CREATE TRIGGER IF NOT EXISTS trg_approval_no_update
BEFORE UPDATE ON proposal_approvals
BEGIN
    SELECT RAISE(
        ABORT,
        'Approval history is append-only'
    );
END;


CREATE TRIGGER IF NOT EXISTS trg_approval_no_delete
BEFORE DELETE ON proposal_approvals
BEGIN
    SELECT RAISE(
        ABORT,
        'Approval history is append-only'
    );
END;


CREATE TRIGGER IF NOT EXISTS trg_approval_no_replace
BEFORE INSERT ON proposal_approvals
WHEN EXISTS (
    SELECT 1
    FROM proposal_approvals a
    WHERE a.approval_id = NEW.approval_id

       OR (
           a.proposal_id = NEW.proposal_id
           AND a.proposal_version = NEW.proposal_version
           AND (
               a.approval_level = NEW.approval_level
               OR a.approver_id = NEW.approver_id
           )
       )
)
BEGIN
    SELECT RAISE(
        ABORT,
        'Approval record already exists'
    );
END;
-- ========================================
-- PROPOSAL STATE TRANSITION PROTECTION
-- ========================================

CREATE TRIGGER IF NOT EXISTS trg_proposal_initial_state
BEFORE INSERT ON proposals
WHEN NEW.status != 'PROPOSED'
     OR NEW.proposal_version != 1
BEGIN
    SELECT RAISE(
        ABORT,
        'New proposal must start at PROPOSED version 1'
    );
END;


CREATE TRIGGER IF NOT EXISTS trg_proposal_approval_gate
BEFORE UPDATE ON proposals
WHEN NEW.status = 'APPROVED'
BEGIN

    -- Require L1 approval

    SELECT RAISE(
        ABORT,
        'L1 approval is required'
    )
    WHERE NOT EXISTS (
        SELECT 1
        FROM proposal_approvals a
        WHERE a.proposal_id = NEW.proposal_id
          AND a.merchant_id = NEW.merchant_id
          AND a.proposal_version = NEW.proposal_version
          AND a.approval_level = 1
    );


    -- Require L2 for high-value or accounting actions

    SELECT RAISE(
        ABORT,
        'L2 approval is required'
    )
    WHERE (
        NEW.amount_vnd > 1000000
        OR NEW.amount_vnd < -1000000
        OR NEW.impacts_books = 1
    )
    AND NOT EXISTS (
        SELECT 1
        FROM proposal_approvals a
        WHERE a.proposal_id = NEW.proposal_id
          AND a.merchant_id = NEW.merchant_id
          AND a.proposal_version = NEW.proposal_version
          AND a.approval_level = 2
    );

END;
-- ========================================
-- VALID PROPOSAL STATE TRANSITIONS
-- ========================================

CREATE TRIGGER IF NOT EXISTS trg_proposal_state_transition
BEFORE UPDATE ON proposals
WHEN OLD.status != NEW.status
BEGIN

    SELECT RAISE(
        ABORT,
        'Invalid proposal state transition'
    )
    WHERE NOT (

        (
            OLD.status = 'PROPOSED'
            AND NEW.status = 'PENDING_L1'
        )

        OR

        (
            OLD.status = 'PENDING_L1'
            AND NEW.status IN (
                'PENDING_L2',
                'APPROVED',
                'REJECTED',
                'PROPOSED',
                'CLOSED_NO_ACTION'
            )
        )

        OR

        (
            OLD.status = 'PENDING_L2'
            AND NEW.status IN (
                'APPROVED',
                'REJECTED',
                'PROPOSED',
                'CLOSED_NO_ACTION'
            )
        )

        OR

        (
            OLD.status = 'APPROVED'
            AND NEW.status = 'EXECUTED'
        )

    );

END;
-- ========================================
-- PROPOSAL VERSION PROTECTION
-- ========================================
CREATE TRIGGER IF NOT EXISTS trg_proposal_version_guard
BEFORE UPDATE ON proposals
BEGIN

    -- Returning a proposal for revision

    SELECT RAISE(
        ABORT,
        'Revision must increment proposal version by 1'
    )
    WHERE OLD.status IN ('PENDING_L1', 'PENDING_L2')
      AND NEW.status = 'PROPOSED'
      AND NEW.proposal_version != OLD.proposal_version + 1;


    -- Editing draft content requires a new version

    SELECT RAISE(
        ABORT,
        'Draft edit must increment proposal version by 1'
    )
    WHERE OLD.status = 'PROPOSED'
      AND NEW.status = 'PROPOSED'
      AND (
          NEW.action_type IS NOT OLD.action_type
          OR NEW.title IS NOT OLD.title
          OR NEW.explanation IS NOT OLD.explanation
          OR NEW.amount_vnd IS NOT OLD.amount_vnd
          OR NEW.impacts_books IS NOT OLD.impacts_books
          OR NEW.is_customer_money IS NOT OLD.is_customer_money
          OR NEW.confidence_level IS NOT OLD.confidence_level
          OR NEW.insufficient_data IS NOT OLD.insufficient_data
          OR NEW.reason IS NOT OLD.reason
      )
      AND NEW.proposal_version != OLD.proposal_version + 1;


    -- Prevent unauthorized version changes

    SELECT RAISE(
        ABORT,
        'Invalid proposal version change'
    )
    WHERE NEW.proposal_version != OLD.proposal_version
      AND NOT (
          (
              OLD.status IN ('PENDING_L1', 'PENDING_L2')
              AND NEW.status = 'PROPOSED'
              AND NEW.proposal_version = OLD.proposal_version + 1
          )
          OR
          (
              OLD.status = 'PROPOSED'
              AND NEW.status = 'PROPOSED'
              AND NEW.proposal_version = OLD.proposal_version + 1
              AND (
                  NEW.action_type IS NOT OLD.action_type
                  OR NEW.title IS NOT OLD.title
                  OR NEW.explanation IS NOT OLD.explanation
                  OR NEW.amount_vnd IS NOT OLD.amount_vnd
                  OR NEW.impacts_books IS NOT OLD.impacts_books
                  OR NEW.is_customer_money IS NOT OLD.is_customer_money
                  OR NEW.confidence_level IS NOT OLD.confidence_level
                  OR NEW.insufficient_data IS NOT OLD.insufficient_data
                  OR NEW.reason IS NOT OLD.reason
              )
          )
      );

END;
-- ========================================
-- PROPOSAL CONTENT PROTECTION
-- ========================================

CREATE TRIGGER IF NOT EXISTS trg_proposal_content_guard
BEFORE UPDATE ON proposals
BEGIN

    -- Protect proposal identity

    SELECT RAISE(
        ABORT,
        'Proposal identity cannot be changed'
    )
    WHERE NEW.proposal_id IS NOT OLD.proposal_id
       OR NEW.merchant_id IS NOT OLD.merchant_id
       OR NEW.order_id IS NOT OLD.order_id
       OR NEW.created_by IS NOT OLD.created_by
       OR NEW.created_at IS NOT OLD.created_at;


    -- Protect proposal content

    SELECT RAISE(
        ABORT,
        'Proposal content can only change during revision'
    )
    WHERE (
        NEW.action_type IS NOT OLD.action_type
        OR NEW.title IS NOT OLD.title
        OR NEW.explanation IS NOT OLD.explanation
        OR NEW.amount_vnd IS NOT OLD.amount_vnd
        OR NEW.impacts_books IS NOT OLD.impacts_books
        OR NEW.is_customer_money IS NOT OLD.is_customer_money
        OR NEW.confidence_level IS NOT OLD.confidence_level
        OR NEW.insufficient_data IS NOT OLD.insufficient_data
    )
    AND NOT (

        -- Allow editing an unsubmitted draft

        (
            OLD.status = 'PROPOSED'
            AND NEW.status = 'PROPOSED'
        )

        OR

        -- Allow revision with a new version

        (
            OLD.status IN ('PENDING_L1', 'PENDING_L2')
            AND NEW.status = 'PROPOSED'
            AND NEW.proposal_version = OLD.proposal_version + 1
        )

    );

END;
-- ========================================
-- PROPOSAL DELETE AND REPLACE PROTECTION
-- ========================================

CREATE TRIGGER IF NOT EXISTS trg_proposal_no_delete
BEFORE DELETE ON proposals
BEGIN
    SELECT RAISE(
        ABORT,
        'Proposal cannot be deleted'
    );
END;


CREATE TRIGGER IF NOT EXISTS trg_proposal_no_replace
BEFORE INSERT ON proposals
WHEN EXISTS (
    SELECT 1
    FROM proposals p
    WHERE p.proposal_id = NEW.proposal_id
)
BEGIN
    SELECT RAISE(
        ABORT,
        'Proposal already exists'
    );
END;
-- ========================================
-- PENDING L2 VALIDATION
-- ========================================

CREATE TRIGGER IF NOT EXISTS trg_proposal_pending_l2_gate
BEFORE UPDATE ON proposals
WHEN OLD.status != NEW.status
     AND NEW.status = 'PENDING_L2'
BEGIN

    -- L1 approval must exist for current version

    SELECT RAISE(
        ABORT,
        'L1 approval is required before entering PENDING_L2'
    )
    WHERE NOT EXISTS (
        SELECT 1
        FROM proposal_approvals a
        WHERE a.proposal_id = NEW.proposal_id
          AND a.merchant_id = NEW.merchant_id
          AND a.proposal_version = NEW.proposal_version
          AND a.approval_level = 1
    );

END;
-- ========================================
-- MANDATORY REASON VALIDATION
-- ========================================

CREATE TRIGGER IF NOT EXISTS trg_proposal_reason_guard
BEFORE UPDATE ON proposals
WHEN OLD.status != NEW.status
BEGIN

    SELECT RAISE(
        ABORT,
        'A reason is required for this action'
    )
    WHERE (

        -- Reject proposal

        NEW.status = 'REJECTED'

        OR

        -- Return for revision

        (
            OLD.status IN ('PENDING_L1', 'PENDING_L2')
            AND NEW.status = 'PROPOSED'
        )

        OR

        -- Close without action

        NEW.status = 'CLOSED_NO_ACTION'

    )
    AND (
        NEW.reason IS NULL
        OR length(trim(
            NEW.reason,
            char(9) || char(10) || char(13) || ' '
        )) = 0
    );

END;
-- ========================================
-- MANUAL NO-ACTION PROTECTION
-- ========================================

CREATE TRIGGER IF NOT EXISTS trg_proposal_no_action_gate
BEFORE UPDATE ON proposals
WHEN OLD.status != NEW.status
     AND NEW.status = 'CLOSED_NO_ACTION'
BEGIN

    -- Require L1 approval

    SELECT RAISE(
        ABORT,
        'L1 approval is required to close without action'
    )
    WHERE NOT EXISTS (
        SELECT 1
        FROM proposal_approvals a
        WHERE a.proposal_id = NEW.proposal_id
          AND a.merchant_id = NEW.merchant_id
          AND a.proposal_version = NEW.proposal_version
          AND a.approval_level = 1
    );


    -- Require L2 for sensitive cases

    SELECT RAISE(
        ABORT,
        'L2 approval is required to close without action'
    )
    WHERE (
        NEW.is_customer_money = 1
        OR NEW.impacts_books = 1
        OR NEW.amount_vnd > 1000000
        OR NEW.amount_vnd < -1000000
    )
    AND NOT EXISTS (
        SELECT 1
        FROM proposal_approvals a
        WHERE a.proposal_id = NEW.proposal_id
          AND a.merchant_id = NEW.merchant_id
          AND a.proposal_version = NEW.proposal_version
          AND a.approval_level = 2
    );

END;
-- ========================================
-- CONSENT AUTHORIZATION PROTECTION
-- ========================================

CREATE TRIGGER IF NOT EXISTS trg_consent_grant_guard
BEFORE INSERT ON merchant_consents
BEGIN

    -- New consent must start as GRANTED

    SELECT RAISE(
        ABORT,
        'New consent must start as GRANTED'
    )
    WHERE NEW.status != 'GRANTED';


    -- Only an active Owner can grant consent

    SELECT RAISE(
        ABORT,
        'Only an active Owner can grant consent'
    )
    WHERE NOT EXISTS (
        SELECT 1
        FROM merchant_memberships m
        JOIN users u
            ON u.user_id = m.user_id
        WHERE m.user_id = NEW.consented_by
          AND m.merchant_id = NEW.merchant_id
          AND m.role = 'OWNER'
          AND m.is_active = 1
          AND u.is_active = 1
    );

END;
-- ========================================
-- CONSENT WITHDRAWAL PROTECTION
-- ========================================

CREATE TRIGGER IF NOT EXISTS trg_consent_withdraw_guard
BEFORE UPDATE ON merchant_consents
BEGIN

    -- Protect original consent information

    SELECT RAISE(
        ABORT,
        'Original consent information cannot be changed'
    )
    WHERE NEW.consent_id IS NOT OLD.consent_id
       OR NEW.merchant_id IS NOT OLD.merchant_id
       OR NEW.consented_by IS NOT OLD.consented_by
       OR NEW.role IS NOT OLD.role
       OR NEW.timestamp IS NOT OLD.timestamp
       OR NEW.consent_purpose IS NOT OLD.consent_purpose
       OR NEW.consent_text_version IS NOT OLD.consent_text_version
       OR NEW.data_scope IS NOT OLD.data_scope
       OR NEW.expiry IS NOT OLD.expiry;


    -- Only allow GRANTED to WITHDRAWN

    SELECT RAISE(
        ABORT,
        'Invalid consent state transition'
    )
    WHERE NOT (
        OLD.status = 'GRANTED'
        AND NEW.status = 'WITHDRAWN'
    );


    -- Only an active Owner can withdraw consent

    SELECT RAISE(
        ABORT,
        'Only an active Owner can withdraw consent'
    )
    WHERE NOT EXISTS (
        SELECT 1
        FROM merchant_memberships m
        JOIN users u
            ON u.user_id = m.user_id
        WHERE m.user_id = NEW.withdrawn_by
          AND m.merchant_id = OLD.merchant_id
          AND m.role = 'OWNER'
          AND m.is_active = 1
          AND u.is_active = 1
    );

END;
-- ========================================
-- CONSENT HISTORY PROTECTION
-- ========================================

CREATE TRIGGER IF NOT EXISTS trg_consent_no_delete
BEFORE DELETE ON merchant_consents
BEGIN
    SELECT RAISE(
        ABORT,
        'Consent history cannot be deleted'
    );
END;


CREATE TRIGGER IF NOT EXISTS trg_consent_no_replace
BEFORE INSERT ON merchant_consents
WHEN EXISTS (
    SELECT 1
    FROM merchant_consents c
    WHERE c.consent_id = NEW.consent_id
)
BEGIN
    SELECT RAISE(
        ABORT,
        'Consent record already exists'
    );
END;
-- ========================================
-- APPROVAL PURPOSE PROTECTION
-- ========================================

CREATE TRIGGER IF NOT EXISTS trg_proposal_action_purpose_guard
BEFORE UPDATE ON proposals
BEGIN

    -- Only a no-action proposal can be closed without action

    SELECT RAISE(
        ABORT,
        'Approval purpose does not allow no-action closure'
    )
    WHERE NEW.status = 'CLOSED_NO_ACTION'
      AND OLD.status != 'CLOSED_NO_ACTION'
      AND NEW.action_type != 'MARK_NO_ACTION';


    -- No-action proposals cannot enter execution workflow

    SELECT RAISE(
        ABORT,
        'No-action proposal cannot enter execution workflow'
    )
    WHERE NEW.action_type = 'MARK_NO_ACTION'
      AND NEW.status IN ('APPROVED', 'EXECUTED');


    -- No-action reason must be available before approval

    SELECT RAISE(
        ABORT,
        'No-action reason is required before submission'
    )
    WHERE OLD.status = 'PROPOSED'
      AND NEW.status = 'PENDING_L1'
      AND NEW.action_type = 'MARK_NO_ACTION'
      AND (
          NEW.reason IS NULL
          OR length(trim(
              NEW.reason,
              char(9) || char(10) || char(13) || ' '
          )) = 0
      );


    -- Freeze the no-action reason during approval

    SELECT RAISE(
        ABORT,
        'No-action reason cannot change during approval'
    )
    WHERE OLD.action_type = 'MARK_NO_ACTION'
      AND OLD.status IN ('PENDING_L1', 'PENDING_L2')
      AND NEW.status IN (
          'PENDING_L1',
          'PENDING_L2',
          'CLOSED_NO_ACTION'
      )
      AND NEW.reason IS NOT OLD.reason;

END;
-- ========================================
-- MANUAL EXECUTION PROTECTION
-- ========================================

CREATE TRIGGER IF NOT EXISTS trg_execution_insert_guard
BEFORE INSERT ON proposals
BEGIN

    SELECT RAISE(
        ABORT,
        'New proposal cannot contain execution metadata'
    )
    WHERE NEW.executed_by IS NOT NULL
       OR NEW.executed_at IS NOT NULL
       OR NEW.external_ref IS NOT NULL;

END;


CREATE TRIGGER IF NOT EXISTS trg_execution_update_guard
BEFORE UPDATE ON proposals
BEGIN

    -- Execution metadata is only allowed in EXECUTED state

    SELECT RAISE(
        ABORT,
        'Execution metadata requires EXECUTED status'
    )
    WHERE NEW.status != 'EXECUTED'
      AND (
          NEW.executed_by IS NOT NULL
          OR NEW.executed_at IS NOT NULL
          OR NEW.external_ref IS NOT NULL
      );


    -- Protect recorded execution history

    SELECT RAISE(
        ABORT,
        'Execution metadata cannot be changed'
    )
    WHERE OLD.status = 'EXECUTED'
      AND (
          NEW.executed_by IS NOT OLD.executed_by
          OR NEW.executed_at IS NOT OLD.executed_at
          OR NEW.external_ref IS NOT OLD.external_ref
      );


    -- Validate the user recording manual execution

    SELECT RAISE(
        ABORT,
        'Invalid execution actor'
    )
    WHERE OLD.status != 'EXECUTED'
      AND NEW.status = 'EXECUTED'
      AND NOT EXISTS (
          SELECT 1
          FROM merchant_memberships m
          JOIN users u
              ON u.user_id = m.user_id
          WHERE m.user_id = NEW.executed_by
            AND m.merchant_id = NEW.merchant_id
            AND m.is_active = 1
            AND u.is_active = 1
      );


    -- Validate execution timestamp and reference

    SELECT RAISE(
        ABORT,
        'Invalid execution metadata'
    )
    WHERE NEW.status = 'EXECUTED'
      AND (
          julianday(NEW.executed_at) IS NULL
          OR NEW.external_ref IS NULL
          OR length(trim(
              NEW.external_ref,
              char(9) || char(10) || char(13) || ' '
          )) = 0
      );

END;
-- ========================================
-- AUDIT ACTOR VALIDATION
-- ========================================

CREATE TRIGGER IF NOT EXISTS trg_audit_actor_guard
BEFORE INSERT ON audit_logs
BEGIN

    SELECT RAISE(
        ABORT,
        'Invalid audit actor membership or role'
    )
    WHERE NEW.actor_role != 'SYSTEM'
      AND NOT EXISTS (
          SELECT 1
          FROM merchant_memberships m
          JOIN users u
              ON u.user_id = m.user_id
          WHERE m.user_id = NEW.actor_id
            AND m.merchant_id = NEW.merchant_id
            AND m.role = NEW.actor_role
            AND m.is_active = 1
            AND u.is_active = 1
      );

END;