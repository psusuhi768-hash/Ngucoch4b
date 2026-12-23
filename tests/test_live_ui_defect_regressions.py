from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / "app.py").read_text(encoding="utf-8")
HTML = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")


def test_live_actor_identity_is_passed_from_authenticated_backend_context():
    assert '"actor_user_id":ctx.get("user_id")' in APP
    assert '"actor_display_name":ctx.get("display_name")' in APP
    assert "state.authenticatedActor=state.liveMode" in HTML
    assert "if (state.liveMode && state.authenticatedActor)" in HTML


def test_live_queue_includes_backend_watchlist_orders():
    assert "const watchRows=Array.isArray(d.watchlist)?d.watchlist:[]" in HTML
    assert "watchRows.forEach(o=>" in HTML
    assert "queueGroup:o.queue_group ?? null" in HTML


def test_match_rate_uses_backend_denominator_not_total_order_count():
    assert "matchRateDenominator:summary.match_rate_denominator ?? null" in HTML
    assert "k.matchRateDenominator" in HTML
    assert "eligible orders matched" in HTML


def test_live_dashboard_maps_channel_ageing_and_non_sales_aggregate_only():
    assert "const channelRows=Array.isArray(d.channels)?d.channels:[]" in HTML
    assert "summary.ageing_buckets" in HTML
    assert "summary.non_sales_credits_vnd" in HTML
    assert "Backend aggregate — non-sales credits" in HTML


def test_evidence_amounts_are_only_shown_when_present_in_backend_source_values():
    assert "values.amount_vnd ?? values.net_vnd ?? values.fee_vnd" in HTML
    assert 'amount:amount===null?"N/A":formatVND(amount)' in HTML


def test_search_rerender_restores_focus_and_selection():
    assert "next.focus()" in HTML
    assert "next.setSelectionRange(start,end)" in HTML


def test_missing_proposal_version_renders_na_not_vnull():
    assert "order.proposalVersion == null ? 'N/A'" in HTML


def test_evidence_record_count_and_distinct_source_table_count_are_separate():
    assert 'addText("Evidence records", evidenceRecords.length)' in HTML
    assert 'addText("Distinct source tables", new Set(evidenceRecords.map(e=>e.source_table).filter(Boolean)).size)' in HTML


def test_parent_render_message_does_not_require_streamlit_flag():
    assert 'event.source !== window.parent' in HTML
    assert 'typeof event.data !== "object"' in HTML
    assert 'event.data.type !== "streamlit:render"' in HTML
    assert 'Array.isArray(args)' in HTML
    assert '|| !event.data.isStreamlitMessage' not in HTML
