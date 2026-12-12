import os
import re
from pathlib import Path
import pandas as pd
import pdfplumber
import plotly.express as px
import streamlit as st
from docx import Document
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

APP_DIR = Path(__file__).resolve().parent
SAMPLE_DATA_PATH = APP_DIR / "sample_data.csv"


def _get_groq_api_key():
    key = os.getenv("GROQ_API_KEY")
    if not key:
        try:
            key = st.secrets.get("GROQ_API_KEY")
        except Exception:
            key = None
    return key


GROQ_API_KEY = _get_groq_api_key()
client = OpenAI(
    api_key=GROQ_API_KEY or "missing-key", base_url="https://api.groq.com/openai/v1"
)

MODEL_NAME = "llama-3.3-70b-versatile"

st.set_page_config(page_title="Business Data Assistant", layout="wide")
st.title("📊 Ask Your Business Data Anything")
st.caption("Upload your sales data and ask questions in plain English")

if not GROQ_API_KEY:
    st.warning("GROQ_API_KEY is not configured. Add it in Streamlit App Settings → Secrets (or .env) to run AI queries.")

if "chat_history" not in st.session_state:
    st.session_state.chat_history = []


# ============ FILE PARSERS ============

def extract_table_from_pdf(pdf_file):
    best_table = None
    best_size = 0
    with pdfplumber.open(pdf_file) as pdf:
        for page in pdf.pages:
            tables = page.extract_tables()
            for table in tables:
                if not table or len(table) < 2:
                    continue
                size = len(table) * len(table[0])
                if size > best_size:
                    best_size = size
                    best_table = table
    if best_table is None:
        return None
    header = best_table[0]
    rows = best_table[1:]
    df = pd.DataFrame(rows, columns=header)
    df = df.dropna(how="all").dropna(axis=1, how="all")
    df = df.map(lambda x: x.strip() if isinstance(x, str) else x)
    for col in df.columns:
        converted = pd.to_numeric(
            df[col].astype(str).str.replace(",", "").str.replace("$", ""),
            errors="coerce",
        )
        if converted.notna().sum() >= len(df) * 0.7:
            df[col] = converted
    return df


def extract_table_from_docx(docx_file):
    doc = Document(docx_file)
    best_table = None
    best_size = 0
    for table in doc.tables:
        rows = [[cell.text.strip() for cell in row.cells] for row in table.rows]
        if len(rows) < 2:
            continue
        size = len(rows) * len(rows[0])
        if size > best_size:
            best_size = size
            best_table = rows
    if best_table is None:
        return None
    header = best_table[0]
    rows = best_table[1:]
    df = pd.DataFrame(rows, columns=header)
    df = df.dropna(how="all").dropna(axis=1, how="all")
    for col in df.columns:
        converted = pd.to_numeric(
            df[col].astype(str).str.replace(",", "").str.replace("$", ""),
            errors="coerce",
        )
        if converted.notna().sum() >= len(df) * 0.7:
            df[col] = converted
    return df


# ============ COLUMN NAME SANITIZATION ============

def make_safe_column_names(columns):
    used = set()
    mapping = {}
    for col in columns:
        safe = re.sub(r"[^0-9a-zA-Z_]+", "_", str(col).strip()).strip("_").lower()
        if not safe:
            safe = "col"
        if safe[0].isdigit():
            safe = f"c_{safe}"
        base, i = safe, 1
        while safe in used:
            safe = f"{base}_{i}"
            i += 1
        used.add(safe)
        mapping[col] = safe
    return mapping


def restore_friendly_names(result, reverse_map):
    """Translate safe internal column names back to friendly names, and drop
    internal helper columns (like month ordering helpers) before the client
    ever sees the answer. Never raises."""
    try:
        if isinstance(result, pd.DataFrame):
            result = result.drop(
                columns=[c for c in result.columns if str(c).endswith("_order")],
                errors="ignore",
            )
            result = result.rename(columns=reverse_map)
            if result.index.name in reverse_map:
                result = result.rename_axis(reverse_map[result.index.name])
            return result
        elif isinstance(result, pd.Series):
            if result.name in reverse_map:
                result = result.rename(reverse_map[result.name])
            if result.index.name in reverse_map:
                result.index = result.index.rename(reverse_map[result.index.name])
            return result
        elif isinstance(result, dict):
            return {
                reverse_map.get(k, k): v
                for k, v in result.items()
                if not str(k).endswith("_order")
            }
        else:
            return result
    except Exception:
        return result


# ============ MONTH-ORDER HELPER (THE NEW FIX) ============
# AI-generated code often gets chronological ordering wrong for month-name
# columns (sorting "April, August, December..." alphabetically instead of
# Jan-Dec). Rather than hoping the AI writes correct month logic every time,
# we detect month-name columns automatically and add a ready-made numeric
# ordering column the AI can just sort by - removing the guesswork entirely.

MONTH_ORDER = [
    "january", "february", "march", "april", "may", "june", "july",
    "august", "september", "october", "november", "december",
]
MONTH_RANK = {m: i + 1 for i, m in enumerate(MONTH_ORDER)}


def add_month_order_helpers(df):
    df = df.copy()
    added_cols = []
    for col in list(df.columns):
        try:
            vals = df[col].dropna().astype(str).str.strip().str.lower()
        except Exception:
            continue
        if len(vals) == 0:
            continue
        if vals.isin(MONTH_RANK).mean() > 0.8:
            order_col = f"{col}_order"
            df[order_col] = (
                df[col].astype(str).str.strip().str.lower().map(MONTH_RANK).reindex(df.index)
            )
            added_cols.append((col, order_col))
    return df, added_cols


# ============ RESULT FORMATTING (fallback path only) ============

def format_result(result):
    try:
        if isinstance(result, pd.DataFrame):
            if result.empty:
                return "No matching records found in the dataset."
            return "```\n" + result.head(30).to_string(index=False) + "\n```"
        elif isinstance(result, pd.Series):
            lines = []
            for idx, val in result.items():
                if isinstance(val, (int, float)):
                    lines.append(f"* **{idx}**: {val:,.2f}")
                else:
                    lines.append(f"* **{idx}**: {val}")
            return "\n".join(lines) if lines else "No data found."
        elif isinstance(result, (int, float)):
            return f"**{result:,.2f}**"
        elif isinstance(result, dict):
            return "\n".join(f"* **{k}**: {v}" for k, v in result.items())
        elif isinstance(result, (list, tuple)):
            return "\n".join(f"* {item}" for item in result)
        elif result is None:
            return "I couldn't find an answer to that in the data."
        else:
            return str(result)
    except Exception as e:
        return f"Result formatting error: {str(e)}"


def summarize_for_synthesis(result):
    try:
        if isinstance(result, pd.DataFrame):
            if result.empty:
                return "No matching rows were found in the dataset."
            trimmed = result.head(30)
            note = "" if len(result) <= 30 else f"\n(showing first 30 of {len(result)} rows)"
            return trimmed.to_string(index=False) + note
        elif isinstance(result, pd.Series):
            return result.head(30).to_string()
        elif isinstance(result, (int, float)):
            return f"{result:,.4f}"
        elif isinstance(result, dict):
            return "\n".join(f"{k}: {v}" for k, v in result.items())
        elif isinstance(result, (list, tuple)):
            return "\n".join(str(item) for item in result)
        elif result is None:
            return "No data was returned."
        else:
            return str(result)[:3000]
    except Exception:
        return str(result)[:1000]


# ============ PREDICTION / FORECAST DETECTION ============

PREDICTION_KEYWORDS = [
    "predict", "forecast", "projection", "next year", "next month", "next quarter",
    "next week", "in the future", "going forward", "will sales", "will revenue",
    "expected sales", "expected revenue", "upcoming month", "future sales",
    "future revenue", "coming months", "coming year",
]


def is_prediction_question(question):
    q = question.lower()
    return any(keyword in q for keyword in PREDICTION_KEYWORDS)


PREDICTION_MESSAGE = (
    "⚠️ This dataset contains historical data only. Future predictions or "
    "forecasting aren't available from this data — I can only analyze what "
    "has already happened."
)


# ============ STEP 1: DATA EXTRACTION ============

def generate_extraction_code(question, safe_df, history, month_helpers):
    schema = f"Columns (use these EXACT names, nothing else): {list(safe_df.columns)}\n"
    schema += f"Data types:\n{safe_df.dtypes.to_string()}\n"
    schema += f"Sample rows:\n{safe_df.head(3).to_string()}"

    month_note = ""
    if month_helpers:
        pairs = ", ".join(f"'{c}' (sort by '{o}' for correct Jan-Dec order)" for c, o in month_helpers)
        month_note = (
            f"\nIMPORTANT: This data has a month-name column: {pairs}. "
            f"NEVER sort or compare the month column alphabetically - it will give the wrong "
            f"order. Always sort_values() using the matching '_order' column instead.\n"
        )

    history_text = ""
    if history:
        recent = history[-3:]
        for turn in recent:
            history_text += f"Previous question: {turn['question']}\n"
            history_text += f"Previous answer: {turn['answer_summary'][:200]}\n"
            if turn.get("code"):
                history_text += f"Previous extraction code:\n{turn['code']}\n\n"

    prompt = f"""You are a data engineer. Given this pandas DataFrame called `df`:

{schema}
{month_note}
Conversation so far:
{history_text if history_text else "(no previous questions yet)"}

Current question: "{question}"

Your ONLY job is to write simple pandas code that EXTRACTS the raw data needed to answer this
question. Do NOT write explanations or narrative text - that is handled separately.

RULES:
1. Assign the extracted data to a variable called `result` - a number, pandas Series, pandas
   DataFrame (relevant columns only), or a small Python dict. Never write a pre-composed sentence.
2. If a chart is explicitly requested, also build a Plotly Express figure assigned to `fig`.
3. ALWAYS use bracket notation df['column_name'] - NEVER dot notation like df.column_name.
4. Only reference columns that appear EXACTLY in the schema above.
5. Limit any returned DataFrame to at most 30 rows.
6. Keep code short and simple - prefer basic groupby/filter/sort/mean/sum over complex logic.

EXAMPLES OF GOOD STYLE:
# Comparison of two items across their rows:
result = df[df['product'].isin(['A', 'B'])][['product', 'return_rate']]

# Trend across months (using the order helper column):
result = df[df['product'] == 'X'].sort_values('month_order')[['month', 'revenue']]

# Reasoning question needing text context:
result = df[df['product'] == 'X'][['month', 'units_sold', 'profit', 'business_insight']]

# A total/aggregate ALONGSIDE supporting detail rows - use a dict, NEVER broadcast
# the total into a repeated column of a DataFrame (that looks like an error later):
subset = df[df['product'] == 'X']
result = {{
    "total_revenue": subset['revenue'].sum(),
    "return_rate_min": subset['return_rate'].min(),
    "return_rate_max": subset['return_rate'].max(),
    "rows": subset[['month', 'revenue', 'return_rate', 'sales_manager_comment']].to_dict(orient="records"),
}}

10. Never use print() statements - they have no effect. Only assign to `result` (and `fig`).

Return ONLY raw executable Python code. No markdown fences, no comments, no explanations.
"""

    response = client.chat.completions.create(
        model=MODEL_NAME,
        max_tokens=1000,
        temperature=0,
        messages=[{"role": "user", "content": prompt}],
    )
    code = response.choices[0].message.content.strip()
    code = code.replace("```python", "").replace("```", "").strip()
    return code


def run_generated_code(code, safe_df):
    local_vars = {"df": safe_df, "pd": pd, "px": px}
    try:
        exec(code, {"pd": pd, "px": px}, local_vars)
        result = local_vars.get("result", "No result produced")
        fig = local_vars.get("fig", None)
        return result, fig, None
    except Exception as e:
        return None, None, str(e)


def extract_data_with_retry(question, safe_df, history, month_helpers, max_retries=4):
    try:
        code = generate_extraction_code(question, safe_df, history, month_helpers)
    except Exception as e:
        return None, f"Couldn't reach the AI service: {e}", None, "FINAL_FAILURE"

    last_error = None
    for attempt in range(max_retries):
        result, fig, error = run_generated_code(code, safe_df)
        if error is None:
            return code, result, fig, None

        last_error = error
        try:
            fix_prompt = f"""This pandas extraction code failed with error: {error}

Available columns (bracket notation only, e.g. df['col_name']): {list(safe_df.columns)}

Code that failed:
{code}

Fix it. Use ONLY bracket notation, never dot notation. Keep it SIMPLE - `result` must be
extracted data (number, Series, DataFrame, or small dict), not a sentence. If a month-name
column is involved, sort using its matching '_order' helper column, never alphabetically.
Return ONLY the corrected raw Python code, no explanation, no markdown fences.
If you genuinely cannot fix it, return exactly this line:
result = "EXTRACTION_FAILED"
"""
            response = client.chat.completions.create(
                model=MODEL_NAME,
                max_tokens=1000,
                temperature=0,
                messages=[{"role": "user", "content": fix_prompt}],
            )
            code = response.choices[0].message.content.strip()
            code = code.replace("```python", "").replace("```", "").strip()
        except Exception as e:
            last_error = str(e)
            break

    return code, last_error, None, "FINAL_FAILURE"


# ============ STEP 2: SYNTHESIS ============

def synthesize_answer(question, result, history):
    data_summary = summarize_for_synthesis(result)

    history_snippet = ""
    if history:
        last = history[-1]
        history_snippet = (
            f'Previous question: "{last["question"]}"\n'
            f'Previous answer: {last["answer_summary"][:300]}\n\n'
        )

    prompt = f"""You are a senior business data analyst presenting findings to a client.

{history_snippet}The client asked: "{question}"

Here is the exact data that was extracted from their dataset to answer this question:
{data_summary}

Write a clear, professional answer using ONLY the data above. Rules:
- Never invent numbers, facts, or reasons not supported by the data given.
- If the question asks "why", "should", "how", "pattern", "justify", "compare", or otherwise
  needs reasoning: structure your answer as 3-6 concise bullet points (each starting with "* "),
  citing specific numbers or quoted comments from the data.
- If the question is a simple direct lookup: answer directly in 1-2 sentences, optionally with
  a short supporting bullet or two.
- If the data is empty or doesn't answer the question, say so plainly instead of guessing.
- Never discuss forecasts or future periods - reason only about what already happened.
- Use markdown bold (**like this**) around key numbers and important terms.
- Be concise - aim for under 150 words unless the question genuinely needs more.
"""

    response = client.chat.completions.create(
        model=MODEL_NAME,
        max_tokens=700,
        temperature=0.3,
        messages=[{"role": "user", "content": prompt}],
    )
    return response.choices[0].message.content.strip()


# ============ ORCHESTRATOR ============

def answer_question(question, safe_df, reverse_map, month_helpers, history, debug_mode=False):
    if is_prediction_question(question):
        return "", PREDICTION_MESSAGE, None

    code, result, fig, hard_error = extract_data_with_retry(question, safe_df, history, month_helpers)

    if hard_error == "FINAL_FAILURE":
        if debug_mode:
            return code or "", f"⚠️ Debug info - extraction error: {result}", None
        return code or "", "I couldn't process that question. Try rephrasing it or asking about a specific column.", None

    if isinstance(result, str) and result.strip() == "EXTRACTION_FAILED":
        return code, "I couldn't process that question. Try rephrasing it or asking about a specific column.", None

    result = restore_friendly_names(result, reverse_map)

    try:
        final_text = synthesize_answer(question, result, history)
    except Exception as e:
        fallback = format_result(result)
        if debug_mode:
            fallback = f"⚠️ Debug info - synthesis error: {e}\n\n{fallback}"
        return code, fallback, fig

    return code, final_text, fig


# ============ DATA SOURCE SELECTION ============

st.write("**Choose your data source:**")
source_type = st.radio(
    "Data source",
    ["Upload CSV/Excel", "Upload PDF", "Upload Word (.docx)", "Use sample demo data"],
    label_visibility="collapsed",
    horizontal=True,
)

debug_mode = st.checkbox("🔧 Debug mode (show raw errors)", value=False)

df = None

if source_type == "Upload CSV/Excel":
    uploaded_file = st.file_uploader("Upload your file", type=["csv", "xlsx"])
    if uploaded_file:
        try:
            if uploaded_file.name.endswith(".csv"):
                df = pd.read_csv(uploaded_file)
            else:
                df = pd.read_excel(uploaded_file)
        except Exception as e:
            st.error(f"Couldn't read that file: {e}")

elif source_type == "Upload PDF":
    st.caption("⚠️ Works best with text-based PDFs that contain clear tables (not scanned images)")
    pdf_file = st.file_uploader("Upload a PDF with tabular data", type=["pdf"])
    if pdf_file:
        with st.spinner("Extracting table from PDF..."):
            try:
                df = extract_table_from_pdf(pdf_file)
                if df is None or df.empty:
                    st.error(
                        "Couldn't find a usable table in this PDF. "
                        "Works best with text-based PDFs — scanned/image PDFs aren't supported."
                    )
                    df = None
            except Exception as e:
                st.error(f"Couldn't process this PDF: {e}")

elif source_type == "Upload Word (.docx)":
    st.caption("⚠️ Your document must contain a table (not just plain paragraphs of text)")
    docx_file = st.file_uploader("Upload a Word document with a table", type=["docx"])
    if docx_file:
        with st.spinner("Extracting table from document..."):
            try:
                df = extract_table_from_docx(docx_file)
                if df is None or df.empty:
                    st.error(
                        "Couldn't find a table in this document. "
                        "Make sure your data is in an actual Word table, not just typed text."
                    )
                    df = None
            except Exception as e:
                st.error(f"Couldn't process this document: {e}")

elif source_type == "Use sample demo data":
    if SAMPLE_DATA_PATH.exists():
        df = pd.read_csv(SAMPLE_DATA_PATH)
    else:
        st.error("Sample dataset (sample_data.csv) was not found in the repository root.")

# ============ MAIN APP ============

if df is not None:
    col_map = make_safe_column_names(list(df.columns))
    reverse_map = {v: k for k, v in col_map.items()}
    safe_df = df.rename(columns=col_map)
    safe_df, month_helpers = add_month_order_helpers(safe_df)

    st.success(f"Loaded {len(df)} rows, {len(df.columns)} columns")
    with st.expander("Preview data"):
        st.dataframe(df.head())

    st.write("Try asking:")
    col1, col2, col3 = st.columns(3)
    example_q = None
    if col1.button("Top 5 products by revenue"):
        example_q = "What are the top 5 products by total revenue?"
    if col2.button("Revenue by region (chart)"):
        example_q = "Show me total revenue by region as a bar chart"
    if col3.button("Sales trend over time"):
        example_q = "Show me total revenue by date as a line chart"

    if example_q:
        with st.spinner("Analyzing your data..."):
            code, answer_text, fig = answer_question(
                example_q, safe_df, reverse_map, month_helpers,
                st.session_state.chat_history, debug_mode
            )
        st.session_state.chat_history.append({
            "question": example_q,
            "answer_summary": answer_text,
            "code": code or "",
            "fig": fig,
        })

    with st.form(key="question_form", clear_on_submit=True):
        question = st.text_input(
            "Or ask your own question:",
            placeholder="Type your question and press Enter...",
        )
        submitted = st.form_submit_button("Ask", type="primary")

    if st.button("Clear conversation"):
        st.session_state.chat_history = []
        st.rerun()

    if submitted and question:
        with st.spinner("Analyzing your data..."):
            code, answer_text, fig = answer_question(
                question, safe_df, reverse_map, month_helpers,
                st.session_state.chat_history, debug_mode
            )
        st.session_state.chat_history.append({
            "question": question,
            "answer_summary": answer_text,
            "code": code or "",
            "fig": fig,
        })

    if st.session_state.chat_history:
        st.divider()
        st.subheader("Conversation")
        for i, turn in enumerate(reversed(st.session_state.chat_history)):
            with st.chat_message("user"):
                st.write(turn["question"])
            with st.chat_message("assistant"):
                st.markdown(turn["answer_summary"])
                if turn["fig"] is not None:
                    st.plotly_chart(turn["fig"], use_container_width=True, key=f"chart_{i}")
                if turn["code"]:
                    with st.expander("See the code"):
                        st.code(turn["code"], language="python")
else:
    st.info("Choose a data source above to get started.")