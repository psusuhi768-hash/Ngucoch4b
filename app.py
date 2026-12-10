import streamlit as st

# ==========================================
# PAGE CONFIGURATION
# ==========================================

st.set_page_config(
    page_title="Merchant Revenue Assurance",
    page_icon="🏦",
    layout="wide",
    initial_sidebar_state="expanded"
)

# ==========================================
# CUSTOM STYLE
# ==========================================

st.markdown("""
<style>
    .main {
        background-color: #f7f9fc;
    }

    .block-container {
        padding-top: 2rem;
        padding-bottom: 2rem;
    }

    [data-testid="stSidebar"] {
        background-color: #10243a;
    }

    [data-testid="stSidebar"] * {
        color: white;
    }

    .page-subtitle {
        color: #64748b;
        font-size: 14px;
    }

    .section-card {
        background-color: white;
        padding: 20px;
        border-radius: 12px;
        border: 1px solid #e2e8f0;
        margin-bottom: 15px;
    }

    .status-pending {
        color: #d97706;
        font-weight: bold;
    }
</style>
""", unsafe_allow_html=True)


# ==========================================
# NAVIGATION
# ==========================================

PAGES = [
    "Merchant Overview",
    "Revenue Dashboard",
    "Channel Performance",
    "Orders & Exceptions",
    "Order Detail & Evidence",
    "AI Investigation & Recommendation",
    "Approval Center",
    "Channel Recommendation"
]

with st.sidebar:
    st.title("🏦 Revenue Assurance")
    st.caption("AI Merchant Revenue Assurance Agent")

    st.divider()

    selected_page = st.radio(
        "NAVIGATION",
        PAGES,
        index=0
    )

    st.divider()

    st.caption("HACK4BIZ COMPETITION 2026")
    st.caption("Prototype – Development Version")


# ==========================================
# REUSABLE COMPONENTS
# ==========================================

def page_header(title, description):
    st.title(title)
    st.markdown(
        f'<p class="page-subtitle">{description}</p>',
        unsafe_allow_html=True
    )
    st.divider()


def empty_state(message="Data will be connected through the Data Client."):
    st.info(message)


def metric_placeholder(columns, labels):
    for col, label in zip(columns, labels):
        col.metric(label, "—", help="Waiting for backend integration")


# ==========================================
# PAGE 1: MERCHANT OVERVIEW
# ==========================================

if selected_page == "Merchant Overview":

    page_header(
        "Merchant Overview",
        "Monitor merchant revenue, payment reconciliation and outstanding exposure."
    )

    col1, col2 = st.columns([2, 1])

    with col1:
        merchant_id = st.selectbox(
            "Select Merchant",
            ["Select merchant...", "MCH-018", "MCH-011"],
            index=0
        )

    with col2:
        st.selectbox(
            "Reporting Period",
            ["All available data", "Last 7 days", "Last 30 days"]
        )

    st.subheader("Merchant Summary")

    metric_placeholder(
        st.columns(4),
        [
            "Total Revenue",
            "Actual Received",
            "Open Exposure",
            "Exception Orders"
        ]
    )

    st.subheader("Reconciliation Status")
    empty_state("Reconciliation overview will appear here.")

    st.subheader("Recent Exceptions")
    empty_state("Recent merchant exceptions will appear here.")


# ==========================================
# PAGE 2: REVENUE DASHBOARD
# ==========================================

elif selected_page == "Revenue Dashboard":

    page_header(
        "Revenue Dashboard",
        "Track expected revenue, actual settlements and financial discrepancies."
    )

    metric_placeholder(
        st.columns(4),
        [
            "Expected Revenue",
            "Actual Received",
            "Total Deductions",
            "Open Exposure"
        ]
    )

    st.subheader("Revenue Overview")
    empty_state("Revenue trend chart will be connected to backend data.")

    st.subheader("Settlement Analysis")
    empty_state("Settlement analysis will appear here.")

    st.subheader("Financial Discrepancies")
    empty_state("Financial discrepancy breakdown will appear here.")


# ==========================================
# PAGE 3: CHANNEL PERFORMANCE
# ==========================================

elif selected_page == "Channel Performance":

    page_header(
        "Channel Performance",
        "Compare payment channels and monitor their settlement performance."
    )

    metric_placeholder(
        st.columns(3),
        [
            "Total Channels",
            "Average Settlement Time",
            "Effective Fee Rate"
        ]
    )

    st.subheader("Channel Comparison")
    empty_state("Channel performance comparison will appear here.")

    st.subheader("Channel Settlement")
    empty_state("Settlement time and fee analysis will appear here.")

    st.subheader("Channel Issues")
    empty_state("Channel-specific exceptions will appear here.")


# ==========================================
# PAGE 4: ORDERS & EXCEPTIONS
# ==========================================

elif selected_page == "Orders & Exceptions":

    page_header(
        "Orders & Exceptions",
        "Review merchant orders and identify reconciliation exceptions."
    )

    col1, col2, col3 = st.columns(3)

    with col1:
        st.selectbox(
            "Order Status",
            ["All statuses", "Matched", "Unmatched", "Exception"]
        )

    with col2:
        st.selectbox(
            "Payment Channel",
            ["All channels", "COD", "Bank Transfer", "E-wallet"]
        )

    with col3:
        st.text_input("Search Order ID", placeholder="Enter order ID")

    st.subheader("Order List")
    empty_state("Order records will be loaded through the Data Client.")

    st.subheader("Exception Summary")
    empty_state("Exception classification will appear here.")


# ==========================================
# PAGE 5: ORDER DETAIL & EVIDENCE
# ==========================================

elif selected_page == "Order Detail & Evidence":

    page_header(
        "Order Detail & Evidence",
        "Inspect individual orders and review supporting reconciliation evidence."
    )

    order_id = st.text_input(
        "Order ID",
        placeholder="Enter order ID"
    )

    if st.button("Search Order"):
        if order_id.strip():
            st.session_state["selected_order_id"] = order_id.strip()
            st.success(f"Selected order: {order_id}")
        else:
            st.warning("Please enter an Order ID.")

    st.subheader("Order Information")
    empty_state("Order details will appear here.")

    st.subheader("Financial Comparison")
    empty_state("Expected and actual payment values will appear here.")

    st.subheader("Supporting Evidence")
    empty_state("Transaction evidence and reconciliation records will appear here.")


# ==========================================
# PAGE 6: AI INVESTIGATION & RECOMMENDATION
# ==========================================

elif selected_page == "AI Investigation & Recommendation":

    page_header(
        "AI Investigation & Recommendation",
        "Use AI to investigate exceptions, explain root causes and propose actions."
    )

    order_id = st.text_input(
        "Order ID to investigate",
        placeholder="Enter order ID"
    )

    investigation_type = st.selectbox(
        "Investigation Type",
        [
            "Full Investigation",
            "Root Cause Analysis",
            "Action Recommendation"
        ]
    )

    if st.button("🔍 Start AI Investigation", type="primary"):
        if order_id.strip():
            st.session_state["investigation_order_id"] = order_id.strip()
            st.info(
                "AI investigation interface is ready. "
                "LLM and backend tools have not been connected yet."
            )
        else:
            st.warning("Please enter an Order ID.")

    st.subheader("Investigation Findings")
    empty_state("AI findings and supporting evidence will appear here.")

    st.subheader("Root Cause Explanation")
    empty_state("AI-generated explanation will appear here.")

    st.subheader("Recommended Actions")
    empty_state("AI action recommendations will appear here.")

    st.caption(
        "AI provides recommendations only. "
        "It does not independently execute financial transactions."
    )


# ==========================================
# PAGE 7: APPROVAL CENTER
# ==========================================

elif selected_page == "Approval Center":

    page_header(
        "Approval Center",
        "Review and approve proposed actions through the Maker-Checker process."
    )

    metric_placeholder(
        st.columns(3),
        [
            "Pending Approvals",
            "Approved Actions",
            "Rejected Actions"
        ]
    )

    st.subheader("Pending Approval Requests")
    empty_state("Approval requests will be loaded from the backend.")

    st.subheader("Approval Details")

    approval_id = st.text_input(
        "Approval Request ID",
        placeholder="Enter approval request ID"
    )

    col1, col2 = st.columns(2)

    with col1:
        st.button("Approve", disabled=True)

    with col2:
        st.button("Reject", disabled=True)

    st.caption(
        "Approval actions will only be enabled after backend "
        "authorization and Maker-Checker integration."
    )


# ==========================================
# PAGE 8: CHANNEL RECOMMENDATION
# ==========================================

elif selected_page == "Channel Recommendation":

    page_header(
        "Channel Recommendation",
        "Evaluate alternative payment channels and VPBank solutions for merchants."
    )

    merchant_id = st.selectbox(
        "Select Merchant",
        ["Select merchant...", "MCH-018", "MCH-011"],
        key="channel_merchant"
    )

    st.subheader("Current Channel Performance")
    empty_state("Current payment channel data will appear here.")

    st.subheader("Alternative Channel Analysis")
    empty_state("Alternative payment channel comparison will appear here.")

    st.subheader("VPBank Alternative")
    empty_state("VPBank product and service recommendations will appear here.")

    st.subheader("AI Recommendation")
    empty_state("AI channel recommendations will appear here.")


# ==========================================
# FOOTER
# ==========================================

st.divider()

st.caption(
    "Hack4Biz Competition 2026 | "
    "AI Merchant Revenue Assurance Agent | "
    "Prototype Development"
)
