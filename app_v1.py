import base64
import io
import json
import os
import re
import uuid
import zlib
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd
import pdfplumber
from docx import Document
from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from openai import OpenAI
from pydantic import BaseModel

load_dotenv()

MODEL_NAME = "llama-3.3-70b-versatile"
BASE_DIR = Path(__file__).resolve().parent
FRONTEND_DIST_DIR = BASE_DIR / "frontend" / "dist"
SAMPLE_DATA_PATH = BASE_DIR / "sample_data.csv"


def get_llm_client() -> OpenAI:
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        raise RuntimeError(
            "GROQ_API_KEY is not set. Add GROQ_API_KEY to your .env file or environment variables."
        )
    return OpenAI(api_key=api_key, base_url="https://api.groq.com/openai/v1")


app = FastAPI(title="Ask Your Business Data Anything - Dialogix v1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173", "*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
if (FRONTEND_DIST_DIR / "assets").exists():
    app.mount("/assets", StaticFiles(directory=str(FRONTEND_DIST_DIR / "assets")), name="assets")

# In-memory session store (keyed by session_id)
SESSIONS: Dict[str, Dict[str, Any]] = {}


def get_session(session_id: Optional[str]) -> tuple[str, Dict[str, Any]]:
    sid = session_id or "default"
    if sid not in SESSIONS:
        SESSIONS[sid] = {
            "df": None,
            "safe_df": None,
            "reverse_map": {},
            "month_helpers": [],
            "filename": None,
            "file_size": None,
            "schema": [],
            "chat_history": [],
        }
    return sid, SESSIONS[sid]


# ============ FILE PARSERS (Preserved Core Logic) ============


def extract_table_from_pdf(pdf_file) -> Optional[pd.DataFrame]:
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


def extract_table_from_docx(docx_file) -> Optional[pd.DataFrame]:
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


def make_safe_column_names(columns: List[Any]) -> Dict[Any, str]:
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


def restore_friendly_names(result: Any, reverse_map: Dict[str, str]) -> Any:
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


# ============ MONTH-ORDER HELPER ============

MONTH_ORDER = [
    "january", "february", "march", "april", "may", "june", "july",
    "august", "september", "october", "november", "december",
]
MONTH_RANK = {m: i + 1 for i, m in enumerate(MONTH_ORDER)}


def add_month_order_helpers(df: pd.DataFrame) -> tuple[pd.DataFrame, List[tuple[str, str]]]:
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


# ============ RESULT FORMATTING ============


def format_result(result: Any) -> str:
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


def summarize_for_synthesis(result: Any) -> str:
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


def is_prediction_question(question: str) -> bool:
    q = question.lower()
    return any(keyword in q for keyword in PREDICTION_KEYWORDS)


PREDICTION_MESSAGE = (
    "This dataset contains historical data only. Future predictions or "
    "forecasting aren't available from this data — I can only analyze what "
    "has already happened."
)


# ============ STEP 1: DATA EXTRACTION ============


def generate_extraction_code(question: str, safe_df: pd.DataFrame, history: list, month_helpers: list) -> str:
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
2. ALWAYS use bracket notation df['column_name'] - NEVER dot notation like df.column_name.
3. Only reference columns that appear EXACTLY in the schema above.
4. Limit any returned DataFrame to at most 30 rows.
5. Keep code short and simple - prefer basic groupby/filter/sort/mean/sum over complex logic.
6. When aggregating by category/product/region/date, return a DataFrame with the grouping column
   and the aggregated numeric column(s) (using `.reset_index()`).

EXAMPLES OF GOOD STYLE:
# Top 5 products by revenue:
result = df.groupby('product_name')['total_revenue'].sum().sort_values(ascending=False).head(5).reset_index()

# Trend across months (using the order helper column):
result = df[df['product'] == 'X'].sort_values('month_order')[['month', 'revenue']]

7. Never use print() statements - they have no effect. Only assign to `result`.

Return ONLY raw executable Python code. No markdown fences, no comments, no explanations.
"""

    client = get_llm_client()
    response = client.chat.completions.create(
        model=MODEL_NAME,
        max_tokens=1000,
        temperature=0,
        messages=[{"role": "user", "content": prompt}],
    )
    code = response.choices[0].message.content.strip()
    code = code.replace("```python", "").replace("```", "").strip()
    return code


def run_generated_code(code: str, safe_df: pd.DataFrame):
    local_vars = {"df": safe_df, "pd": pd}
    try:
        exec(code, {"pd": pd}, local_vars)
        result = local_vars.get("result", "No result produced")
        return result, None
    except Exception as e:
        return None, str(e)


def extract_data_with_retry(question: str, safe_df: pd.DataFrame, history: list, month_helpers: list, max_retries: int = 4):
    try:
        code = generate_extraction_code(question, safe_df, history, month_helpers)
    except Exception as e:
        return None, f"Couldn't reach the AI service: {e}", "FINAL_FAILURE"

    last_error = None
    for _ in range(max_retries):
        result, error = run_generated_code(code, safe_df)
        if error is None:
            return code, result, None

        last_error = error
        try:
            client = get_llm_client()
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

    return code, last_error, "FINAL_FAILURE"


# ============ STEP 2: SYNTHESIS & STRUCTURED INSIGHTS ============


def synthesize_answer(question: str, result: Any, history: list) -> str:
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

Write a clear, concise summary answer using ONLY the data above. Rules:
- Never invent numbers, facts, or reasons not supported by the data given.
- Start with a direct, scannable 1-2 sentence executive summary citing key figures.
- If helpful, add 2-3 short bullet points (each starting with "* ").
- If the data is empty or doesn't answer the question, say so plainly instead of guessing.
- Never discuss forecasts or future periods - reason only about what already happened.
- Use markdown bold (**like this**) around key numbers and important terms.
- Be concise - aim for under 110 words.
"""

    client = get_llm_client()
    response = client.chat.completions.create(
        model=MODEL_NAME,
        max_tokens=500,
        temperature=0.3,
        messages=[{"role": "user", "content": prompt}],
    )
    return response.choices[0].message.content.strip()


def _format_metric_value(val: float, col_name: str = "") -> str:
    lower = col_name.lower()
    is_currency = any(k in lower for k in ["revenue", "sales", "price", "cost", "profit", "amount", "total"])
    prefix = "$" if is_currency else ""
    abs_val = abs(val)
    if abs_val >= 1_000_000:
        return f"{prefix}{val / 1_000_000:,.2f}M"
    if abs_val >= 10_000:
        return f"{prefix}{val / 1_000:,.1f}K"
    if float(val).is_integer() and not is_currency:
        return f"{int(val):,}"
    return f"{prefix}{val:,.2f}"


def _clean_col_title(name: str) -> str:
    return str(name).replace("_", " ").strip().title()


def build_structured_insights(
    question: str,
    result: Any,
    df: pd.DataFrame,
) -> tuple[Optional[Dict[str, Any]], List[Dict[str, str]], List[Dict[str, Any]]]:
    """Build chart_data, kpi_summary (3 metrics), and export_rows from extracted result."""
    chart_data: Optional[Dict[str, Any]] = None
    kpi_summary: List[Dict[str, str]] = []
    export_rows: List[Dict[str, Any]] = []

    work_df: Optional[pd.DataFrame] = None

    if isinstance(result, pd.DataFrame) and not result.empty:
        work_df = result.copy()
    elif isinstance(result, pd.Series) and not result.empty:
        idx_name = result.index.name or "Category"
        val_name = result.name or "Value"
        work_df = result.reset_index()
        work_df.columns = [idx_name, val_name]

    if work_df is not None and not work_df.empty:
        # Prepare export rows (limit to 100 for payload safety)
        export_df = work_df.head(100).copy()
        export_rows = export_df.fillna("").to_dict(orient="records")

        numeric_cols = [c for c in work_df.columns if pd.api.types.is_numeric_dtype(work_df[c])]
        non_numeric_cols = [c for c in work_df.columns if c not in numeric_cols]

        if numeric_cols:
            primary_num = numeric_cols[0]
            label_col = non_numeric_cols[0] if non_numeric_cols else None

            chart_df = work_df.head(12).copy()
            if label_col:
                labels = [str(x) for x in chart_df[label_col].tolist()]
            else:
                labels = [f"Row {i + 1}" for i in range(len(chart_df))]

            bar_values = [
                round(float(x), 2) if pd.notna(x) else 0.0
                for x in chart_df[primary_num].tolist()
            ]

            # Build trend line values: use second numeric column if available,
            # otherwise compute % share of total so the combo chart is always grounded.
            if len(numeric_cols) >= 2:
                sec_col = numeric_cols[1]
                line_label = _clean_col_title(sec_col)
                line_values = [
                    round(float(x), 2) if pd.notna(x) else 0.0
                    for x in chart_df[sec_col].tolist()
                ]
            else:
                total_sum = sum(bar_values) or 1.0
                line_label = "Share (%)"
                line_values = [round((v / total_sum) * 100, 1) for v in bar_values]

            chart_data = {
                "title": f"{_clean_col_title(primary_num)} by {_clean_col_title(label_col)}" if label_col else _clean_col_title(primary_num),
                "labels": labels,
                "bar_label": _clean_col_title(primary_num),
                "bar_values": bar_values,
                "line_label": line_label,
                "line_values": line_values,
                "is_currency": any(
                    k in primary_num.lower()
                    for k in ["revenue", "sales", "price", "cost", "profit", "amount", "total"]
                ),
            }

            # Compute 3 grounded KPIs
            series_vals = pd.to_numeric(work_df[primary_num], errors="coerce").dropna()
            total_val = float(series_vals.sum()) if not series_vals.empty else 0.0
            avg_val = float(series_vals.mean()) if not series_vals.empty else 0.0

            top_label = "Top Item"
            top_val_str = "—"
            growth_str = "—"
            if not series_vals.empty:
                max_idx = series_vals.idxmax()
                max_val = float(series_vals.loc[max_idx])
                top_name = str(work_df.loc[max_idx, label_col]) if label_col else f"Row {max_idx}"
                top_val_str = f"{top_name} ({_format_metric_value(max_val, primary_num)})"
                if avg_val > 0:
                    vs_avg = ((max_val - avg_val) / avg_val) * 100
                    growth_str = f"+{vs_avg:.1f}% vs avg"
                else:
                    growth_str = f"{len(work_df)} records"

            kpi_summary = [
                {
                    "label": f"Total {_clean_col_title(primary_num)}",
                    "value": _format_metric_value(total_val, primary_num),
                    "subtext": f"Across {len(work_df)} results",
                    "highlight": True,
                },
                {
                    "label": "Top Performer",
                    "value": top_val_str,
                    "subtext": f"Highest {_clean_col_title(primary_num).lower()}",
                    "highlight": False,
                },
                {
                    "label": "Average / Spread",
                    "value": _format_metric_value(avg_val, primary_num),
                    "subtext": growth_str,
                    "highlight": False,
                },
            ]
    elif isinstance(result, (int, float)):
        kpi_summary = [
            {
                "label": "Query Result",
                "value": _format_metric_value(float(result), question),
                "subtext": "Computed from active dataset",
                "highlight": True,
            },
            {
                "label": "Dataset Rows",
                "value": f"{len(df):,}",
                "subtext": "Total records scanned",
                "highlight": False,
            },
            {
                "label": "Schema Columns",
                "value": str(len(df.columns)),
                "subtext": "Available fields",
                "highlight": False,
            },
        ]
    elif isinstance(result, dict):
        items = list(result.items())[:3]
        for idx, (k, v) in enumerate(items):
            val_display = _format_metric_value(float(v), str(k)) if isinstance(v, (int, float)) else str(v)[:40]
            kpi_summary.append({
                "label": _clean_col_title(str(k)),
                "value": val_display,
                "subtext": "Extracted metric",
                "highlight": idx == 0,
            })

    # Ensure we always return 3 KPI blocks if dataset is loaded and kpi_summary is short
    if not kpi_summary and df is not None:
        kpi_summary = [
            {
                "label": "Rows Analyzed",
                "value": f"{len(df):,}",
                "subtext": "Active dataset",
                "highlight": True,
            },
            {
                "label": "Columns",
                "value": str(len(df.columns)),
                "subtext": "Detected schema fields",
                "highlight": False,
            },
            {
                "label": "Query Status",
                "value": "Complete",
                "subtext": "Historical analysis",
                "highlight": False,
            },
        ]

    return chart_data, kpi_summary, export_rows


# ============ ORCHESTRATOR ============


def answer_question(
    question: str,
    df: pd.DataFrame,
    safe_df: pd.DataFrame,
    reverse_map: Dict[str, str],
    month_helpers: list,
    history: list,
) -> Dict[str, Any]:
    if is_prediction_question(question):
        return {
            "question": question,
            "answer_text": PREDICTION_MESSAGE,
            "chart_data": None,
            "kpi_summary": [
                {"label": "Mode", "value": "Historical Only", "subtext": "Forecasting disabled", "highlight": True},
                {"label": "Rows Available", "value": f"{len(df):,}", "subtext": "Past records", "highlight": False},
                {"label": "Columns", "value": str(len(df.columns)), "subtext": "Schema fields", "highlight": False},
            ],
            "export_rows": [],
            "schema": [str(c) for c in df.columns],
            "code": "",
        }

    code, result, hard_error = extract_data_with_retry(question, safe_df, history, month_helpers)

    if hard_error == "FINAL_FAILURE" or (isinstance(result, str) and result.strip() == "EXTRACTION_FAILED"):
        err_msg = (
            str(result)
            if hard_error == "FINAL_FAILURE" and "GROQ_API_KEY" in str(result)
            else "I couldn't process that question. Try rephrasing it or asking about a specific column."
        )
        return {
            "question": question,
            "answer_text": err_msg,
            "chart_data": None,
            "kpi_summary": [],
            "export_rows": [],
            "schema": [str(c) for c in df.columns],
            "code": code or "",
        }

    result = restore_friendly_names(result, reverse_map)

    try:
        final_text = synthesize_answer(question, result, history)
    except Exception:
        final_text = format_result(result)

    chart_data, kpi_summary, export_rows = build_structured_insights(question, result, df)

    return {
        "question": question,
        "answer_text": final_text,
        "chart_data": chart_data,
        "kpi_summary": kpi_summary,
        "export_rows": export_rows,
        "schema": [str(c) for c in df.columns],
        "code": code or "",
    }


def _format_file_size(num_bytes: int) -> str:
    if num_bytes < 1024:
        return f"{num_bytes} B"
    if num_bytes < 1024 * 1024:
        return f"{num_bytes / 1024:.1f} KB"
    return f"{num_bytes / (1024 * 1024):.1f} MB"


def encode_dataset_token(df: pd.DataFrame, filename: str, size_bytes: int) -> str:
    """Serialize DataFrame into a compact zlib+base64 token for stateless serverless calls."""
    payload = {
        "filename": filename,
        "size_bytes": size_bytes,
        "split": json.loads(df.to_json(orient="split", date_format="iso")),
    }
    compressed = zlib.compress(json.dumps(payload).encode("utf-8"), level=6)
    return base64.urlsafe_b64encode(compressed).decode("ascii")


def decode_dataset_token(token: str) -> tuple[pd.DataFrame, str, int]:
    raw = zlib.decompress(base64.urlsafe_b64decode(token.encode("ascii")))
    payload = json.loads(raw.decode("utf-8"))
    df = pd.read_json(io.StringIO(json.dumps(payload["split"])), orient="split")
    return df, payload.get("filename", "uploaded_file"), int(payload.get("size_bytes", 0))


def _store_dataframe(session: Dict[str, Any], df: pd.DataFrame, filename: str, size_bytes: int) -> Dict[str, Any]:
    col_map = make_safe_column_names(list(df.columns))
    reverse_map = {v: k for k, v in col_map.items()}
    safe_df = df.rename(columns=col_map)
    safe_df, month_helpers = add_month_order_helpers(safe_df)
    schema = [str(c) for c in df.columns]

    session["df"] = df
    session["safe_df"] = safe_df
    session["reverse_map"] = reverse_map
    session["month_helpers"] = month_helpers
    session["filename"] = filename
    session["file_size"] = _format_file_size(size_bytes)
    session["schema"] = schema

    return {
        "filename": filename,
        "file_size": session["file_size"],
        "row_count": int(len(df)),
        "col_count": int(len(df.columns)),
        "schema": schema,
        "dataset_token": encode_dataset_token(df, filename, size_bytes),
    }


# ============ API ENDPOINTS ============


class AskRequest(BaseModel):
    question: str
    session_id: Optional[str] = "default"
    dataset_token: Optional[str] = None
    history: Optional[List[Dict[str, Any]]] = None


class SessionRequest(BaseModel):
    session_id: Optional[str] = "default"


@app.get("/api/health")
def health_check():
    return {"status": "ok"}


@app.get("/")
def serve_index():
    index_file = FRONTEND_DIST_DIR / "index.html"
    if index_file.exists():
        return FileResponse(str(index_file))
    return {"status": "ok", "message": "FastAPI backend running. Start React frontend or build frontend/dist."}


@app.get("/api/state")
def get_state(session_id: str = "default"):
    sid, session = get_session(session_id)
    df = session["df"]
    return {
        "session_id": sid,
        "loaded": df is not None,
        "filename": session["filename"],
        "file_size": session["file_size"],
        "row_count": int(len(df)) if df is not None else 0,
        "col_count": int(len(df.columns)) if df is not None else 0,
        "schema": session["schema"],
        "chat_history": session["chat_history"],
    }


@app.post("/api/demo")
def load_demo(req: SessionRequest = SessionRequest()):
    sid, session = get_session(req.session_id)
    if not SAMPLE_DATA_PATH.exists():
        raise HTTPException(status_code=404, detail="sample_data.csv not found.")
    df = pd.read_csv(SAMPLE_DATA_PATH)
    size_bytes = SAMPLE_DATA_PATH.stat().st_size
    meta = _store_dataframe(session, df, "sample_data.csv", size_bytes)
    return {"session_id": sid, **meta}


@app.post("/api/upload")
async def upload_file(file: UploadFile = File(...), session_id: str = "default"):
    sid, session = get_session(session_id)
    raw = await file.read()
    filename = file.filename or "uploaded_file"
    ext = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""

    try:
        bio = io.BytesIO(raw)
        if ext == "csv":
            df = pd.read_csv(bio)
        elif ext in ("xlsx", "xls"):
            df = pd.read_excel(bio)
        elif ext == "pdf":
            df = extract_table_from_pdf(bio)
            if df is None or df.empty:
                raise HTTPException(
                    status_code=400,
                    detail="Couldn't find a usable table in this PDF. Works best with text-based PDFs.",
                )
        elif ext == "docx":
            df = extract_table_from_docx(bio)
            if df is None or df.empty:
                raise HTTPException(
                    status_code=400,
                    detail="Couldn't find a table in this Word document.",
                )
        else:
            raise HTTPException(status_code=400, detail=f"Unsupported file type: .{ext}")
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Couldn't read that file: {e}")

    meta = _store_dataframe(session, df, filename, len(raw))
    return {"session_id": sid, **meta}


@app.post("/api/ask")
def ask_question(req: AskRequest):
    sid, session = get_session(req.session_id)
    if session["df"] is None and req.dataset_token:
        try:
            restored_df, restored_name, restored_size = decode_dataset_token(req.dataset_token)
            _store_dataframe(session, restored_df, restored_name, restored_size)
        except Exception:
            pass

    if session["df"] is None:
        raise HTTPException(status_code=400, detail="Please upload a file or load Demo Data first.")

    question = req.question.strip()
    if not question:
        raise HTTPException(status_code=400, detail="Question cannot be empty.")

    effective_history = session["chat_history"] if session["chat_history"] else (req.history or [])

    payload = answer_question(
        question=question,
        df=session["df"],
        safe_df=session["safe_df"],
        reverse_map=session["reverse_map"],
        month_helpers=session["month_helpers"],
        history=effective_history,
    )

    session["chat_history"].append({
        "id": str(uuid.uuid4())[:8],
        "question": question,
        "answer_summary": payload["answer_text"],
        "code": payload["code"],
        "chart_data": payload["chart_data"],
        "kpi_summary": payload["kpi_summary"],
        "export_rows": payload["export_rows"],
    })

    return payload


@app.post("/api/clear")
def clear_history(req: SessionRequest = SessionRequest()):
    sid, session = get_session(req.session_id)
    session["chat_history"] = []
    return {"session_id": sid, "cleared": True}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app:app", host="127.0.0.1", port=8000, reload=True)
