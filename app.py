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

st.set_page_config(
    page_title="Ask Your Business Data Anything — Dialogix",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)


def inject_custom_css():
    st.markdown(
        """
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Plus+Jakarta+Sans:wght@500;600;700&display=swap');

        html, body, [class*="css"] {
            font-family: 'Plus Jakarta Sans', 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
        }

        /* Hide default Streamlit clutter while keeping sidebar toggle */
        #MainMenu {visibility: hidden;}
        footer {visibility: hidden;}
        [data-testid="stDecoration"] {display: none;}
        header[data-testid="stHeader"] {
            background: rgba(255, 255, 255, 0.9);
            backdrop-filter: blur(8px);
        }

        /* Main canvas spacing */
        .block-container {
            padding-top: 1.75rem !important;
            padding-bottom: 2.5rem !important;
            max-width: 1180px;
        }

        /* Dark Sidebar matching #18181B */
        section[data-testid="stSidebar"] {
            background-color: #18181B !important;
            border-right: 1px solid #27272A !important;
        }
        section[data-testid="stSidebar"] * {
            color: #FAFAFA;
        }
        section[data-testid="stSidebar"] .stCaption,
        section[data-testid="stSidebar"] small {
            color: #A1A1AA !important;
        }
        section[data-testid="stSidebar"] [data-testid="stFileUploaderDropzone"] {
            background-color: #27272A !important;
            border: 1px dashed #3F3F46 !important;
            border-radius: 10px !important;
        }
        section[data-testid="stSidebar"] [data-testid="stFileUploaderDropzone"]:hover {
            border-color: #F97316 !important;
        }
        section[data-testid="stSidebar"] .stButton > button {
            background-color: #27272A !important;
            color: #FAFAFA !important;
            border: 1px solid #3F3F46 !important;
            border-radius: 8px !important;
        }
        section[data-testid="stSidebar"] .stButton > button:hover {
            border-color: #F97316 !important;
            color: #FFFFFF !important;
        }

        /* Sidebar custom cards & schema pills */
        .sb-brand {
            display: flex;
            align-items: flex-start;
            gap: 11px;
            margin-bottom: 14px;
        }
        .sb-logo {
            width: 36px;
            height: 36px;
            min-width: 36px;
            border-radius: 10px;
            background: #F97316;
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 18px;
            box-shadow: 0 2px 10px rgba(249, 115, 22, 0.35);
        }
        .sb-title {
            font-size: 14.5px;
            font-weight: 700;
            line-height: 1.25;
            color: #FAFAFA;
        }
        .sb-status {
            display: flex;
            align-items: center;
            gap: 6px;
            font-size: 12px;
            color: #A1A1AA;
            margin-top: 3px;
        }
        .sb-dot {
            width: 7px;
            height: 7px;
            border-radius: 50%;
            display: inline-block;
        }
        .sb-dot-active { background: #10B981; }
        .sb-dot-idle { background: #52525B; }

        .sb-section-label {
            font-size: 10.5px;
            font-weight: 600;
            letter-spacing: 0.08em;
            color: #71717A !important;
            text-transform: uppercase;
            margin: 14px 0 6px;
        }
        .sb-card {
            background: #27272A;
            border: 1px solid #323236;
            border-radius: 10px;
            padding: 11px 12px;
            margin-bottom: 10px;
        }
        .sb-card-title {
            font-size: 12.5px;
            font-weight: 600;
            color: #FAFAFA;
            word-break: break-word;
        }
        .sb-card-sub {
            font-size: 11.5px;
            color: #A1A1AA !important;
            margin-top: 2px;
        }
        .sb-pills {
            display: flex;
            flex-wrap: wrap;
            gap: 6px;
            margin-top: 4px;
        }
        .sb-pill {
            background: #222226;
            border: 1px solid #3F3F46;
            color: #D4D4D8 !important;
            font-size: 11px;
            font-weight: 500;
            padding: 3px 9px;
            border-radius: 999px;
        }

        /* Hero Header */
        .hero-bar {
            display: flex;
            align-items: center;
            justify-content: space-between;
            flex-wrap: wrap;
            gap: 12px;
            padding-bottom: 14px;
            border-bottom: 1px solid #E4E4E7;
            margin-bottom: 18px;
        }
        .hero-badge {
            font-size: 12px;
            font-weight: 600;
            color: #71717A;
            margin-bottom: 4px;
        }
        .hero-badge strong {
            color: #18181B;
        }
        .hero-title {
            font-size: 24px;
            font-weight: 700;
            letter-spacing: -0.02em;
            color: #18181B;
            margin: 0;
        }
        .hero-sub {
            font-size: 13.5px;
            color: #71717A;
            margin-top: 3px;
        }
        .hero-status-pill {
            display: inline-flex;
            align-items: center;
            gap: 7px;
            background: #FAFAFA;
            border: 1px solid #E4E4E7;
            border-radius: 999px;
            padding: 6px 13px;
            font-size: 12.5px;
            font-weight: 500;
            color: #18181B;
        }

        /* KPI Cards */
        .kpi-card {
            background: #FFFFFF;
            border: 1px solid #E4E4E7;
            border-radius: 12px;
            padding: 14px 16px;
            box-shadow: 0 1px 2px rgba(0, 0, 0, 0.02);
        }
        .kpi-card-accent {
            border-left: 3px solid #F97316;
        }
        .kpi-label {
            font-size: 11.5px;
            font-weight: 600;
            color: #71717A;
            text-transform: uppercase;
            letter-spacing: 0.04em;
        }
        .kpi-value {
            font-size: 22px;
            font-weight: 700;
            color: #18181B;
            letter-spacing: -0.02em;
            margin-top: 4px;
        }
        .kpi-sub {
            font-size: 12px;
            color: #10B981;
            font-weight: 500;
            margin-top: 2px;
        }
        .kpi-sub-muted {
            color: #71717A;
        }

        /* Refined main buttons & tabs */
        .stTabs [data-baseweb="tab-list"] {
            gap: 8px;
            border-bottom: 1px solid #E4E4E7;
            margin-bottom: 14px;
        }
        .stTabs [data-baseweb="tab"] {
            font-weight: 600;
            font-size: 13.5px;
            color: #71717A;
            padding: 8px 14px;
        }
        .stTabs [aria-selected="true"] {
            color: #F97316 !important;
        }
        .stButton > button {
            border-radius: 999px !important;
            border: 1px solid #E4E4E7 !important;
            background: #FFFFFF !important;
            color: #18181B !important;
            font-size: 13px !important;
            font-weight: 500 !important;
            transition: border-color 0.15s ease, background 0.15s ease;
        }
        .stButton > button:hover {
            border-color: #F97316 !important;
            background: #FFF7ED !important;
            color: #18181B !important;
        }

        /* Chat messages */
        [data-testid="stChatMessage"] {
            border: 1px solid #E4E4E7;
            border-radius: 14px;
            padding: 14px 18px;
            background: #FFFFFF;
            margin-bottom: 10px;
        }

        /* Empty onboarding card */
        .empty-card {
            border: 1px dashed #D4D4D8;
            border-radius: 14px;
            background: #FAFAFA;
            padding: 36px 24px;
            text-align: center;
            margin-top: 16px;
        }
        .empty-card h3 {
            font-size: 18px;
            font-weight: 700;
            color: #18181B;
            margin-bottom: 6px;
        }
        .empty-card p {
            font-size: 13.5px;
            color: #71717A;
            max-width: 520px;
            margin: 0 auto;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


inject_custom_css()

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

def _style_plotly_fig(fig):
    if fig is None:
        return None
    try:
        fig.update_layout(
            template="plotly_white",
            paper_bgcolor="#FFFFFF",
            plot_bgcolor="#FFFFFF",
            font=dict(family="Plus Jakarta Sans, Inter, sans-serif", color="#18181B"),
            margin=dict(l=16, r=16, t=42, b=16),
            colorway=["#F97316", "#475569", "#94A3B8", "#FB923C", "#10B981"],
        )
    except Exception:
        pass
    return fig


def _result_to_dataframe(result):
    if isinstance(result, pd.DataFrame) and not result.empty:
        return result
    if isinstance(result, pd.Series) and not result.empty:
        return result.reset_index()
    return None


def answer_question(question, safe_df, reverse_map, month_helpers, history, debug_mode=False):
    if is_prediction_question(question):
        return "", PREDICTION_MESSAGE, None, None

    code, result, fig, hard_error = extract_data_with_retry(question, safe_df, history, month_helpers)

    if hard_error == "FINAL_FAILURE":
        if debug_mode:
            return code or "", f"⚠️ Debug info - extraction error: {result}", None, None
        return code or "", "I couldn't process that question. Try rephrasing it or asking about a specific column.", None, None

    if isinstance(result, str) and result.strip() == "EXTRACTION_FAILED":
        return code, "I couldn't process that question. Try rephrasing it or asking about a specific column.", None, None

    result = restore_friendly_names(result, reverse_map)
    export_df = _result_to_dataframe(result)
    fig = _style_plotly_fig(fig)

    try:
        final_text = synthesize_answer(question, result, history)
    except Exception as e:
        fallback = format_result(result)
        if debug_mode:
            fallback = f"⚠️ Debug info - synthesis error: {e}\n\n{fallback}"
        return code, fallback, fig, export_df

    return code, final_text, fig, export_df


def _format_compact_num(val, is_currency=False):
    prefix = "$" if is_currency else ""
    abs_val = abs(val)
    if abs_val >= 1_000_000:
        return f"{prefix}{val / 1_000_000:,.2f}M"
    if abs_val >= 10_000:
        return f"{prefix}{val / 1_000:,.1f}K"
    if float(val).is_integer() and not is_currency:
        return f"{int(val):,}"
    return f"{prefix}{val:,.2f}"


def _build_suggested_questions(df):
    cols_lower = {str(c).lower(): str(c) for c in df.columns}
    suggestions = []

    num_cols = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])]
    cat_cols = [c for c in df.columns if not pd.api.types.is_numeric_dtype(df[c])]

    if "product_name" in cols_lower and "total_revenue" in cols_lower:
        suggestions.append(("Top 5 products by revenue", "What are the top 5 products by total revenue?"))
    elif cat_cols and num_cols:
        suggestions.append((f"Top 5 {cat_cols[0]} by {num_cols[0]}", f"What are the top 5 {cat_cols[0]} by {num_cols[0]}?"))

    if "region" in cols_lower and "total_revenue" in cols_lower:
        suggestions.append(("Revenue by region (chart)", "Show me total revenue by region as a bar chart"))
    elif len(cat_cols) >= 2 and num_cols:
        suggestions.append((f"{num_cols[0]} by {cat_cols[-1]}", f"Show me {num_cols[0]} by {cat_cols[-1]} as a bar chart"))

    if "date" in cols_lower and "total_revenue" in cols_lower:
        suggestions.append(("Sales trend over time", "Show me total revenue by date as a line chart"))
    elif num_cols:
        suggestions.append((f"Summary of {num_cols[0]}", f"Give me a breakdown of {num_cols[0]} across the dataset"))

    while len(suggestions) < 3:
        suggestions.append(("Key dataset highlights", "Summarize the most important patterns in this dataset"))

    return suggestions[:3]


# ============ SIDEBAR (DARK THEME #18181B) ============

df = None
active_filename = None
active_filesize = None

with st.sidebar:
    st.markdown(
        """
        <div class="sb-brand">
            <div class="sb-logo">📊</div>
            <div>
                <div class="sb-title">Ask Your Business Data Anything</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown('<div class="sb-section-label">SOURCE</div>', unsafe_allow_html=True)
    source_type = st.radio(
        "Data source",
        ["Upload CSV/Excel", "Upload PDF", "Upload Word (.docx)", "Use sample demo data"],
        label_visibility="collapsed",
    )

    if source_type == "Upload CSV/Excel":
        uploaded_file = st.file_uploader("Upload CSV or Excel", type=["csv", "xlsx"])
        if uploaded_file:
            try:
                if uploaded_file.name.endswith(".csv"):
                    df = pd.read_csv(uploaded_file)
                else:
                    df = pd.read_excel(uploaded_file)
                active_filename = uploaded_file.name
                active_filesize = f"{uploaded_file.size / 1024:.1f} KB" if uploaded_file.size < 1024 * 1024 else f"{uploaded_file.size / (1024 * 1024):.1f} MB"
            except Exception as e:
                st.error(f"Couldn't read that file: {e}")

    elif source_type == "Upload PDF":
        st.caption("Works best with text-based PDFs containing clear tables.")
        pdf_file = st.file_uploader("Upload PDF table", type=["pdf"])
        if pdf_file:
            with st.spinner("Extracting table from PDF..."):
                try:
                    df = extract_table_from_pdf(pdf_file)
                    if df is None or df.empty:
                        st.error("Couldn't find a usable table in this PDF.")
                        df = None
                    else:
                        active_filename = pdf_file.name
                        active_filesize = f"{pdf_file.size / 1024:.1f} KB"
                except Exception as e:
                    st.error(f"Couldn't process this PDF: {e}")

    elif source_type == "Upload Word (.docx)":
        st.caption("Your document must contain an actual Word table.")
        docx_file = st.file_uploader("Upload Word table", type=["docx"])
        if docx_file:
            with st.spinner("Extracting table from document..."):
                try:
                    df = extract_table_from_docx(docx_file)
                    if df is None or df.empty:
                        st.error("Couldn't find a table in this document.")
                        df = None
                    else:
                        active_filename = docx_file.name
                        active_filesize = f"{docx_file.size / 1024:.1f} KB"
                except Exception as e:
                    st.error(f"Couldn't process this document: {e}")

    elif source_type == "Use sample demo data":
        if SAMPLE_DATA_PATH.exists():
            df = pd.read_csv(SAMPLE_DATA_PATH)
            active_filename = "sample_data.csv"
            size_b = SAMPLE_DATA_PATH.stat().st_size
            active_filesize = f"{size_b / 1024:.1f} KB"
        else:
            st.error("Sample dataset (sample_data.csv) was not found in the repository root.")

    st.markdown('<div class="sb-section-label">ACTIVE DATASET</div>', unsafe_allow_html=True)
    if df is not None:
        st.markdown(
            f"""
            <div class="sb-card">
                <div class="sb-card-title">
                    <span class="sb-dot sb-dot-active"></span>&nbsp; {active_filename}
                </div>
                <div class="sb-card-sub">{active_filesize or ""} &bull; {len(df):,} rows &bull; {len(df.columns)} columns</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        st.markdown('<div class="sb-section-label">SCHEMA</div>', unsafe_allow_html=True)
        pills_html = "".join(f'<span class="sb-pill">{c}</span>' for c in df.columns[:18])
        st.markdown(f'<div class="sb-pills">{pills_html}</div>', unsafe_allow_html=True)
    else:
        st.markdown(
            """
            <div class="sb-card">
                <div class="sb-card-title"><span class="sb-dot sb-dot-idle"></span>&nbsp; No file loaded</div>
                <div class="sb-card-sub">Select a source above to begin</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.divider()
    debug_mode = st.checkbox("🔧 Debug mode (show raw errors)", value=False)
    if st.button("Clear conversation", use_container_width=True):
        st.session_state.chat_history = []
        st.rerun()


# ============ MAIN WORKSPACE ============

status_badge = (
    f'<span class="hero-status-pill"><span class="sb-dot sb-dot-active"></span> {active_filename}</span>'
    if df is not None
    else '<span class="hero-status-pill"><span class="sb-dot sb-dot-idle"></span> Waiting for dataset</span>'
)

st.markdown(
    f"""
    <div class="hero-bar">
        <div>
            <div class="hero-badge"><strong>AI Canvas</strong> / Dialogix Workspace</div>
            <h1 class="hero-title">Ask Your Business Data Anything</h1>
            <div class="hero-sub">Upload spreadsheets or document tables and explore instant insights, charts, and summaries.</div>
        </div>
        <div>{status_badge}</div>
    </div>
    """,
    unsafe_allow_html=True,
)

if not GROQ_API_KEY:
    st.warning("GROQ_API_KEY is not configured. Add it in Streamlit App Settings → Secrets (or .env) to run AI queries.")


def _run_and_append_question(q_text, safe_df, reverse_map, month_helpers, debug_mode):
    with st.spinner("Analyzing your data..."):
        code, answer_text, fig, export_df = answer_question(
            q_text, safe_df, reverse_map, month_helpers, st.session_state.chat_history, debug_mode
        )
    st.session_state.chat_history.append({
        "question": q_text,
        "answer_summary": answer_text,
        "code": code or "",
        "fig": fig,
        "export_df": export_df,
    })


if df is not None:
    col_map = make_safe_column_names(list(df.columns))
    reverse_map = {v: k for k, v in col_map.items()}
    safe_df = df.rename(columns=col_map)
    safe_df, month_helpers = add_month_order_helpers(safe_df)

    # Executive KPI Summary Cards
    numeric_cols = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])]
    completeness = float(df.notna().mean().mean() * 100) if len(df) > 0 and len(df.columns) > 0 else 100.0

    primary_col = None
    for candidate in numeric_cols:
        if any(k in str(candidate).lower() for k in ["revenue", "sales", "amount", "total", "profit", "price"]):
            primary_col = candidate
            break
    if primary_col is None and numeric_cols:
        primary_col = numeric_cols[0]

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        st.markdown(
            f"""
            <div class="kpi-card kpi-card-accent">
                <div class="kpi-label">Total Rows</div>
                <div class="kpi-value">{len(df):,}</div>
                <div class="kpi-sub">Active records</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with k2:
        st.markdown(
            f"""
            <div class="kpi-card">
                <div class="kpi-label">Schema Columns</div>
                <div class="kpi-value">{len(df.columns)}</div>
                <div class="kpi-sub kpi-sub-muted">{len(numeric_cols)} numeric fields</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with k3:
        if primary_col is not None:
            is_curr = any(k in str(primary_col).lower() for k in ["revenue", "sales", "amount", "total", "profit", "price"])
            total_val = float(df[primary_col].dropna().sum())
            st.markdown(
                f"""
                <div class="kpi-card">
                    <div class="kpi-label">Total {str(primary_col).replace('_', ' ').title()}</div>
                    <div class="kpi-value">{_format_compact_num(total_val, is_curr)}</div>
                    <div class="kpi-sub">Sum across dataset</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                f"""
                <div class="kpi-card">
                    <div class="kpi-label">Data Completeness</div>
                    <div class="kpi-value">{completeness:.1f}%</div>
                    <div class="kpi-sub">Non-null cells</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
    with k4:
        if primary_col is not None:
            is_curr = any(k in str(primary_col).lower() for k in ["revenue", "sales", "amount", "total", "profit", "price"])
            avg_val = float(df[primary_col].dropna().mean()) if df[primary_col].notna().any() else 0.0
            st.markdown(
                f"""
                <div class="kpi-card">
                    <div class="kpi-label">Avg {str(primary_col).replace('_', ' ').title()}</div>
                    <div class="kpi-value">{_format_compact_num(avg_val, is_curr)}</div>
                    <div class="kpi-sub kpi-sub-muted">{completeness:.1f}% completeness</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                f"""
                <div class="kpi-card">
                    <div class="kpi-label">Text Fields</div>
                    <div class="kpi-value">{len(df.columns) - len(numeric_cols)}</div>
                    <div class="kpi-sub kpi-sub-muted">Categorical / text</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

    st.markdown("<div style='height: 14px;'></div>", unsafe_allow_html=True)

    # Clean Tabbed Workspace
    tab_chat, tab_explorer, tab_visuals = st.tabs([
        "💬 AI Data Assistant",
        "🗂️ Data Explorer & Summary",
        "📈 Visual Insights",
    ])

    with tab_chat:
        suggestions = _build_suggested_questions(df)
        st.caption("Quick suggestions:")
        sc1, sc2, sc3 = st.columns(3)
        clicked_q = None
        if sc1.button(suggestions[0][0], use_container_width=True, key="sug_0"):
            clicked_q = suggestions[0][1]
        if sc2.button(suggestions[1][0], use_container_width=True, key="sug_1"):
            clicked_q = suggestions[1][1]
        if sc3.button(suggestions[2][0], use_container_width=True, key="sug_2"):
            clicked_q = suggestions[2][1]

        if clicked_q:
            _run_and_append_question(clicked_q, safe_df, reverse_map, month_helpers, debug_mode)

        user_prompt = st.chat_input("Ask your data anything...")
        if user_prompt:
            _run_and_append_question(user_prompt, safe_df, reverse_map, month_helpers, debug_mode)

        if st.session_state.chat_history:
            for i, turn in enumerate(st.session_state.chat_history):
                with st.chat_message("user"):
                    st.write(turn["question"])
                with st.chat_message("assistant"):
                    st.markdown(turn["answer_summary"])
                    if turn.get("fig") is not None:
                        st.plotly_chart(turn["fig"], use_container_width=True, key=f"chat_fig_{i}")
                    action_col1, action_col2 = st.columns([1, 4])
                    if turn.get("export_df") is not None:
                        csv_bytes = turn["export_df"].to_csv(index=False).encode("utf-8")
                        action_col1.download_button(
                            "Export CSV",
                            data=csv_bytes,
                            file_name=f"insight_{i + 1}.csv",
                            mime="text/csv",
                            key=f"dl_csv_{i}",
                        )
                    if turn.get("code"):
                        with st.expander("See generated Python code"):
                            st.code(turn["code"], language="python")
        else:
            st.info("Click a suggestion pill above or type a question in the chat bar below.")

    with tab_explorer:
        exp_head_col1, exp_head_col2 = st.columns([3, 1])
        exp_head_col1.subheader("Dataset Preview")
        exp_head_col2.download_button(
            "Download Full CSV",
            data=df.to_csv(index=False).encode("utf-8"),
            file_name=active_filename if str(active_filename).endswith(".csv") else "dataset.csv",
            mime="text/csv",
            use_container_width=True,
        )
        st.dataframe(df, use_container_width=True, height=340)

        st.subheader("Summary Statistics")
        st.dataframe(df.describe(include="all").T, use_container_width=True)

    with tab_visuals:
        cat_cols = [c for c in df.columns if not pd.api.types.is_numeric_dtype(df[c])]
        if numeric_cols and cat_cols:
            vcol1, vcol2 = st.columns(2)
            selected_cat = vcol1.selectbox("Group by column", cat_cols, index=0)
            default_num_idx = numeric_cols.index(primary_col) if primary_col in numeric_cols else 0
            selected_num = vcol2.selectbox("Metric column", numeric_cols, index=default_num_idx)

            grouped = (
                df.groupby(selected_cat, dropna=True)[selected_num]
                .sum()
                .sort_values(ascending=False)
                .head(10)
                .reset_index()
            )
            bar_fig = px.bar(
                grouped,
                x=selected_cat,
                y=selected_num,
                title=f"Top {len(grouped)} {selected_cat} by {selected_num}",
                color_discrete_sequence=["#475569"],
            )
            bar_fig.update_traces(
                marker_color=[
                    "#F97316" if idx == 0 else ("#475569" if idx % 2 == 1 else "#94A3B8")
                    for idx in range(len(grouped))
                ]
            )
            _style_plotly_fig(bar_fig)
            st.plotly_chart(bar_fig, use_container_width=True, key="viz_bar")

            date_like = [c for c in df.columns if "date" in str(c).lower() or "month" in str(c).lower()]
            if date_like:
                dcol = date_like[0]
                trend_df = df.groupby(dcol, dropna=True)[selected_num].sum().reset_index().sort_values(dcol)
                line_fig = px.line(
                    trend_df,
                    x=dcol,
                    y=selected_num,
                    markers=True,
                    title=f"{selected_num} Trend by {dcol}",
                    color_discrete_sequence=["#F97316"],
                )
                _style_plotly_fig(line_fig)
                st.plotly_chart(line_fig, use_container_width=True, key="viz_line")
        elif numeric_cols:
            selected_num = st.selectbox("Select numeric column", numeric_cols)
            hist_fig = px.histogram(
                df,
                x=selected_num,
                title=f"Distribution of {selected_num}",
                color_discrete_sequence=["#F97316"],
            )
            _style_plotly_fig(hist_fig)
            st.plotly_chart(hist_fig, use_container_width=True, key="viz_hist")
        else:
            st.info("Upload a dataset with numeric columns to generate automatic visual insights.")
else:
    st.markdown(
        """
        <div class="empty-card">
            <h3>Select a data source in the sidebar to begin</h3>
            <p>
                Upload a CSV, Excel workbook, PDF table, or Word (.docx) table—or select
                <strong>Use sample demo data</strong> in the left sidebar to explore instantly.
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )