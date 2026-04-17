import streamlit as st
import requests
import uuid

st.set_page_config(page_title="NorthStar Banking AI", layout="wide", page_icon="🏦")
st.title("🏦 NorthStar Banking AI Assistant")

# ── Session state bootstrap ───────────────────────────────────────────────────
if "session_id" not in st.session_state:
    st.session_state.session_id = str(uuid.uuid4())

if "messages" not in st.session_state:
    st.session_state.messages = []   # list of dicts: role, content, + optional metadata

# ── Sidebar ───────────────────────────────────────────────────────────────────
with st.sidebar:
    st.header("⚙️ Settings")
    api_base = st.text_input("API Base URL", value="http://localhost:8000")
    query_url  = f"{api_base}/api/v1/query"
    upload_url = f"{api_base}/api/v1/ingest"
    docs_url   = f"{api_base}/admin/documents"

    col1, col2 = st.columns(2)
    with col1:
        if st.button("🗑️ Clear Chat"):
            st.session_state.messages = []
            st.rerun()
    with col2:
        if st.button("🆕 New Session"):
            st.session_state.session_id = str(uuid.uuid4())
            st.session_state.messages = []
            st.rerun()

    st.caption(f"Session: `{st.session_state.session_id[:8]}…`")
    st.caption(f"Messages in history: {len(st.session_state.messages)}")
    st.divider()

    # ── PDF Upload ────────────────────────────────────────────────────────────
    st.header("📄 Ingest PDFs")
    uploaded_files = st.file_uploader(
        "Select PDF(s)",
        type=["pdf"],
        accept_multiple_files=True,
        key="pdf_uploader",
    )

    if st.button("⬆️ Ingest Selected PDFs"):
        if not uploaded_files:
            st.warning("Please select at least one PDF.")
        else:
            with st.spinner("Ingesting PDFs — this may take a minute…"):
                files_payload = [
                    ("files", (f.name, f.read(), "application/pdf"))
                    for f in uploaded_files
                ]
                try:
                    resp = requests.post(upload_url, files=files_payload, timeout=600)
                    resp.raise_for_status()
                    data = resp.json()
                    for r in data.get("results", []):
                        if r.get("status") == "success":
                            st.success(
                                f"✅ **{r['filename']}** — {r['chunks_ingested']} chunks"
                            )
                        else:
                            st.error(
                                f"❌ **{r.get('filename', 'unknown')}**: {r.get('message')}"
                            )
                except Exception as exc:
                    st.error(f"Upload failed: {exc}")

    st.divider()

    # ── Ingested documents list ───────────────────────────────────────────────
    st.header("📚 Ingested Documents")
    if st.button("🔄 Refresh List"):
        st.rerun()

    try:
        doc_resp = requests.get(docs_url, timeout=10)
        doc_resp.raise_for_status()
        docs = doc_resp.json().get("documents", [])
        if docs:
            for d in docs:
                ingested = str(d.get("ingested_at", ""))[:19]
                st.caption(
                    f"📖 **{d['filename']}**\n"
                    f"   {d['chunk_count']} chunks · {ingested}"
                )
        else:
            st.info("No documents ingested yet.")
    except Exception:
        st.warning("Could not reach API to list documents.")


# ── Helper: render one assistant message with all metadata ────────────────────
def render_assistant_message(msg: dict):
    st.markdown(msg["content"])

    rephrased = msg.get("rephrased_queries", [])
    if rephrased:
        attempts = msg.get("rephrase_attempts", len(rephrased))
        with st.expander(f"🔄 Query rephrased {attempts} time(s)"):
            for idx, rq in enumerate(rephrased):
                st.caption(f"Attempt {idx + 1}: {rq}")

    sql_query = msg.get("sql_query")
    sql_result = msg.get("sql_result")
    if sql_query:
        with st.expander("🔍 SQL Query Executed"):
            st.code(sql_query, language="sql")
            if sql_result:
                st.write("**Result:**")
                st.text(sql_result)

    retrieved = msg.get("retrieved_results", [])
    if retrieved:
        with st.expander(f"📚 Source Chunks ({len(retrieved)})"):
            for i, chunk in enumerate(retrieved):
                score = chunk.get("relevance_score") or chunk.get("similarity") or "?"
                score_str = f"{score:.4f}" if isinstance(score, float) else str(score)
                st.markdown(f"**Chunk {i + 1}** · Score: `{score_str}`")
                st.info(chunk.get("content", "—"))
                page = chunk.get("page_number") or chunk.get("page") or "?"
                src  = chunk.get("source_file") or chunk.get("source") or "Unknown"
                chunk_type = chunk.get("chunk_type") or chunk.get("element_type") or ""
                st.caption(f"📄 {src} · Page {page} · {chunk_type}")
                st.divider()


# ── Render existing chat history ──────────────────────────────────────────────
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        if msg["role"] == "assistant":
            render_assistant_message(msg)
        else:
            st.markdown(msg["content"])


# ── Chat input ────────────────────────────────────────────────────────────────
user_input = st.chat_input("Ask about accounts, transactions, loans, policies, rates…")

if user_input:
    # Build history payload from all previous messages (role + content only)
    history_payload = [
        {"role": m["role"], "content": m["content"]}
        for m in st.session_state.messages
    ]

    # Show user message immediately
    st.session_state.messages.append({"role": "user", "content": user_input})
    with st.chat_message("user"):
        st.markdown(user_input)

    payload = {"query": user_input, "chat_history": history_payload}

    try:
        with st.spinner("Thinking… (routing to SQL / RAG)"):
            res = requests.post(query_url, json=payload, timeout=240)
            res.raise_for_status()
            data = res.json()

        answer            = data.get("answer", "No answer generated.")
        retrieved_results = data.get("retrieved_results", [])
        sql_query         = data.get("sql_query") or ""
        sql_result        = data.get("sql_result") or ""
        rephrased_queries = data.get("rephrased_queries", [])
        rephrase_attempts = data.get("rephrase_attempts", 0)

        assistant_msg = {
            "role": "assistant",
            "content": answer,
            "retrieved_results": retrieved_results,
            "sql_query": sql_query,
            "sql_result": sql_result,
            "rephrased_queries": rephrased_queries,
            "rephrase_attempts": rephrase_attempts,
        }
        st.session_state.messages.append(assistant_msg)

        with st.chat_message("assistant"):
            render_assistant_message(assistant_msg)

    except requests.exceptions.HTTPError as exc:
        err = f"API error {exc.response.status_code}: {exc.response.text[:300]}"
        st.error(f"❌ {err}")
        st.session_state.messages.append({"role": "assistant", "content": err})
    except Exception as exc:
        err = f"Error: {exc}"
        st.error(f"❌ {err}")
        st.session_state.messages.append({"role": "assistant", "content": err})