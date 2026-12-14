"""Owner dashboard: approvals (with product fixes that become aliases), orders, aliases,
evaluation results.

Run: streamlit run dashboard/app.py
It shares DATABASE_URL and CHECKPOINT_DB with the bot, so approving here resumes the same
paused conversation and the retailer gets the read-back on Telegram.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bolorder.fmt import money  # noqa: E402
from bolorder.rules.units import canonical_unit  # noqa: E402
from bolorder.runtime import build_conversation, build_services  # noqa: E402

UNITS = ["case", "unit", "dozen", "strip", "kg"]

st.set_page_config(page_title="BolOrder", layout="wide")


@st.cache_resource
def get_conversation():
    return build_conversation(build_services())


conv = get_conversation()
repo = conv.svc.repo
st.title("BolOrder owner dashboard")

tab_approve, tab_orders, tab_aliases, tab_eval = st.tabs(
    ["Approvals", "Orders", "Learned aliases", "Evaluation"])

with tab_approve:
    pending = repo.orders(status="pending_approval")
    if not pending:
        st.caption("Nothing waiting for approval.")
    for o in pending:
        retailer = repo.retailer(o.retailer_id)
        state = conv.state(o.retailer_id)
        with st.container(border=True):
            st.markdown(f"**{retailer.shop_name}** ({o.retailer_id}) | order `{o.order_id}` "
                        f"| Rs {money(o.total)}")
            st.caption(o.note or "")
            edited = []
            for i, ln in enumerate(state.get("lines", [])):
                options = [opt["sku"] for opt in ln.get("options", [])]
                if ln.get("sku") and ln["sku"] not in options:
                    options.insert(0, ln["sku"])
                if not options:
                    continue
                c1, c2, c3 = st.columns([3, 1, 1])
                sku = c1.selectbox(f"'{ln['mention']}'", options, key=f"{o.order_id}-sku{i}",
                                   format_func=lambda s: f"{s}  {repo.product(s).name}")
                qty = c2.number_input("qty", min_value=0.0, value=float(ln.get("qty") or 1),
                                      key=f"{o.order_id}-qty{i}")
                # start at the unit the shop said, so approving unchanged keeps the order
                said = canonical_unit(ln.get("spoken_unit"), conv.svc.units_csv) or "unit"
                unit = c3.selectbox("unit", UNITS, index=UNITS.index(said) if said in UNITS
                                    else UNITS.index("unit"), key=f"{o.order_id}-unit{i}")
                if qty > 0:
                    edited.append({"sku": sku, "qty": qty, "unit": unit,
                                   "mention": ln["mention"], "was": ln.get("sku")})
            teach = st.checkbox("Remember my product choices as aliases for this shop",
                                value=True, key=f"{o.order_id}-teach")
            b1, b2 = st.columns(2)
            if b1.button("Approve", key=f"{o.order_id}-ok", type="primary"):
                aliases = [{"alias": e["mention"], "sku": e["sku"]} for e in edited
                           if teach and e["sku"] != e["was"]]
                conv.owner_decision(o.order_id, "approve",
                                    lines=[{k: e[k] for k in ("sku", "qty", "unit")}
                                           for e in edited] or None,
                                    aliases=aliases or None)
                st.success("Approved; the shop gets the read-back on Telegram.")
                st.rerun()
            if b2.button("Reject", key=f"{o.order_id}-no"):
                conv.owner_decision(o.order_id, "reject")
                st.rerun()

with tab_orders:
    orders = repo.orders(limit=200)
    names = {}
    for o in orders:
        if o.retailer_id not in names:
            r = repo.retailer(o.retailer_id)
            names[o.retailer_id] = r.shop_name if r else ""
    st.dataframe(pd.DataFrame([{"order": o.order_id,
                                "shop": f"{names.get(o.retailer_id, '')} ({o.retailer_id})",
                                "created": o.created_at, "status": o.status,
                                "total_rs": o.total, "confirmed_by_shop": o.retailer_confirmed,
                                "owner": o.owner_decision} for o in orders]),
                 hide_index=True, width="stretch")

with tab_aliases:
    rows = [{"alias": a.alias_text, "sku": a.sku, "shop": a.retailer_id or "all",
             "source": a.source, "added": a.created_at} for a in repo.aliases()]
    if rows:
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    else:
        st.caption("No learned aliases yet; they appear when you fix a product match.")

with tab_eval:
    reports = sorted(Path("results").glob("eval_*.md"))
    if reports:
        st.markdown(reports[-1].read_text(encoding="utf-8"))
    else:
        st.caption("Run `make eval` to create results/eval_<date>.md.")
