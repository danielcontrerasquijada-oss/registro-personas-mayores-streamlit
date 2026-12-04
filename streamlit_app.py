"""Dashboard de personas mayores con autenticación y acceso por asignación.

Los registros se consultan con Supabase Auth y RLS. Cada profesional accede
solo a las fichas asignadas a su cuenta; el administrador puede ver todas.
"""

from datetime import date
import base64
from html import escape
from io import BytesIO
import json
import re
import urllib.error
import urllib.request

import pandas as pd
import plotly.express as px
import streamlit as st
import streamlit.components.v1 as components
from streamlit_autorefresh import st_autorefresh
from supabase import ClientOptions, create_client


TABLE = "registro_adultos_mayores"
TEXT_COLUMNS = [
    "rut", "nombres", "apellido_paterno", "apellido_materno", "sexo",
    "comuna", "direccion", "telefono", "prevision_salud", "tramo_rsh",
    "vive_solo", "red_apoyo", "efam", "barthel_grado", "mmse_interpretacion",
    "pfeiffer_interpretacion", "yesavage_interpretacion", "diagnostico_principal",
    "polifarmacia", "clasificacion_social", "profesional_evaluador",
    "programa_centro", "derivacion", "observaciones",
]
INTEGER_COLUMNS = [
    "edad", "barthel_puntaje", "mmse_puntaje", "pfeiffer_errores",
    "yesavage_puntaje", "n_medicamentos", "hospitalizaciones_ultimo_ano",
    "caidas_ultimo_ano", "escala_sociofamiliar",
]
DECIMAL_COLUMNS = ["peso_kg", "talla_m", "imc"]
DATE_COLUMNS = ["fecha_nacimiento", "fecha_evaluacion"]


st.set_page_config(
    page_title="Registro de Personas Mayores",
    page_icon="👵",
    layout="wide",
)

st.markdown("""
<style>
  :root { --hospital-ink:#193b48; --hospital-petrol:#174b59; --hospital-sage:#6f9987; --hospital-mint:#e7f0eb; --hospital-paper:#f7f6f1; --hospital-gold:#c5a66a; --hospital-line:#dfe7e3; }
  .stApp { background:var(--hospital-paper); }
  .main .block-container { max-width:1500px; padding-top:1.8rem; padding-bottom:3rem; }
  [data-testid="stSidebar"] { background:linear-gradient(180deg,#153e4c 0%,#1d505b 100%); border-right:1px solid #123642; }
  [data-testid="stSidebar"] p, [data-testid="stSidebar"] label, [data-testid="stSidebar"] span { color:#eff5f2; }
  [data-testid="stSidebar"] button { border-radius:11px; }
  [data-testid="stSidebar"] [data-testid="stBaseButton-secondary"],
  [data-testid="stSidebar"] button[kind="secondary"] {
    background:#f7f6f1 !important; border:1px solid #c9d6cf !important;
    color:#174b59 !important; opacity:1 !important; font-weight:800 !important;
  }
  [data-testid="stSidebar"] [data-testid="stBaseButton-secondary"] *,
  [data-testid="stSidebar"] button[kind="secondary"] * {
    color:#174b59 !important; opacity:1 !important;
  }
  [data-testid="stSidebar"] [data-testid="stBaseButton-secondary"]:hover,
  [data-testid="stSidebar"] button[kind="secondary"]:hover {
    background:#e7f0eb !important; border-color:#c5a66a !important;
  }
  [data-testid="stSidebar"] [role="radiogroup"] { gap:.35rem; }
  [data-testid="stSidebar"] [role="radio"] { background:#ffffff0b; border:1px solid #ffffff12; border-radius:10px; padding:.42rem .55rem; }
  [data-testid="stSidebar"] [role="radio"]:has(input:checked) { background:#ffffff20; border-color:#b9d2c7; }
  .care-brand { display:flex; align-items:center; gap:10px; padding:10px 7px 18px; margin-bottom:13px; border-bottom:1px solid #ffffff27; color:#fff; }
  .care-brand b { display:block; font-size:.92rem; color:#fff; }
  .care-brand small { display:block; margin-top:3px; color:#d3e2dd; font-size:.72rem; }
  .care-mark { display:grid; place-items:center; width:36px; height:36px; border-radius:12px; background:#c5a66a; color:#173e4b; font-size:1.35rem; font-weight:900; }
  .nav-caption { color:#d7caa8; font-size:.66rem; font-weight:850; letter-spacing:.16em; padding:10px 7px 3px; }
  h1, h2, h3 { color:var(--hospital-ink); letter-spacing:-.025em; }
  .dash-kicker { color:#8b7750; font-size:.71rem; font-weight:850; letter-spacing:.16em; text-transform:uppercase; margin-bottom:.35rem; }
  .dash-subtitle { color:#64777b; font-size:.96rem; margin:-.55rem 0 1.2rem; }
  .dash-status { display:inline-block; background:#eaf2ec; color:#386858; border:1px solid #cadbd0; border-radius:999px; padding:.45rem .76rem; font-size:.72rem; font-weight:800; letter-spacing:.04em; }
  .hospital-hero { background:linear-gradient(112deg,#173e4b 0%,#245968 72%,#47796f 100%); border-radius:18px; padding:24px 28px; color:#fff; margin:0 0 1.15rem; box-shadow:0 9px 25px rgba(23,62,75,.13); }
  .hospital-hero .eyebrow { color:#d6c69e; font-size:.67rem; font-weight:800; letter-spacing:.18em; text-transform:uppercase; }
  .hospital-hero h1 { color:#fff; font-size:2rem; margin:.35rem 0 .3rem; letter-spacing:-.04em; }
  .hospital-hero p { color:#dce9e6; font-size:.9rem; margin:0; }
  .hospital-hero .badge { display:inline-block; margin-top:13px; background:#ffffff18; border:1px solid #ffffff30; color:#f3f5ed; padding:5px 10px; border-radius:999px; font-size:.68rem; font-weight:700; }
  .kpi-card { min-height:128px; background:#fff; border:1px solid var(--hospital-line); border-top:4px solid var(--accent); border-radius:15px; padding:17px 19px; box-shadow:0 5px 15px rgba(35,65,63,.055); }
  .kpi-label { color:#63777b; font-size:.77rem; font-weight:750; line-height:1.35; min-height:2.1em; }
  .kpi-value { color:var(--hospital-ink); font-size:2rem; font-weight:800; line-height:1.1; margin-top:.28rem; }
  .kpi-note { color:#879692; font-size:.73rem; margin-top:.38rem; }
  .risk-mini { background:#fff; border:1px solid var(--hospital-line); border-left:3px solid var(--accent); border-radius:11px; padding:11px 13px; margin:0 0 10px; box-shadow:0 3px 9px rgba(35,65,63,.035); }
  .risk-mini span { display:block; color:#657977; font-size:.71rem; font-weight:750; margin-bottom:5px; }
  .risk-mini b { display:block; color:var(--hospital-ink); font-size:1.18rem; line-height:1.2; }
  .risk-track { height:4px; background:#eef1ec; border-radius:4px; margin-top:8px; overflow:hidden; }
  .risk-track i { display:block; height:100%; border-radius:4px; }
  .insight-card { background:#edf3ed; border-left:4px solid var(--hospital-sage); border-radius:10px; padding:14px 17px; color:#294951; margin:.4rem 0 1.25rem; line-height:1.55; }
  .section-label { color:#7b725d; font-size:.72rem; font-weight:850; letter-spacing:.12em; text-transform:uppercase; margin:.55rem 0 .72rem; }
  div[data-testid="stMultiSelect"] > label, div[data-testid="stSelectbox"] > label { color:#496267; font-size:.77rem; font-weight:750; }
  div[data-testid="stMultiSelect"] [data-baseweb="select"] > div, div[data-testid="stSelectbox"] [data-baseweb="select"] > div { border-color:#cddbd4; border-radius:10px; background:#fff; }
  div[data-testid="stButton"] button, div[data-testid="stDownloadButton"] button { border-radius:11px; font-weight:750; min-height:2.7rem; transition:all .16s ease; }
  div[data-testid="stButton"] button[kind="primary"], div[data-testid="stDownloadButton"] button[kind="primary"] { background:#347b69; border:1px solid #347b69; color:#fff; box-shadow:0 4px 10px rgba(52,123,105,.18); }
  div[data-testid="stButton"] button[kind="primary"]:hover, div[data-testid="stDownloadButton"] button[kind="primary"]:hover { background:#286653; border-color:#286653; transform:translateY(-1px); }
  div[data-testid="stButton"] button:not([kind="primary"]), div[data-testid="stDownloadButton"] button:not([kind="primary"]) { background:#fff; border:1px solid #b7ccc1; color:#28594f; }
  div[data-testid="stButton"] button:not([kind="primary"]):hover { background:#edf4ef; border-color:#6f9987; color:#174b59; }
  div[data-testid="stDataFrame"] { border:1px solid var(--hospital-line); border-radius:12px; overflow:hidden; }
  @media (max-width:760px) { .main .block-container { padding-left:1rem; padding-right:1rem; } .hospital-hero { padding:20px; } .hospital-hero h1 { font-size:1.55rem; } .kpi-card { min-height:112px; padding:13px; } .kpi-value { font-size:1.65rem; } }
</style>
""", unsafe_allow_html=True)


def get_supabase_client():
    """Devuelve un cliente aislado en la sesión actual de Streamlit."""
    if "supabase_client" not in st.session_state:
        url = st.secrets.get("SUPABASE_URL", "").strip()
        key = st.secrets.get("SUPABASE_KEY", "").strip()
        if not url or not key:
            raise ValueError(
                "Falta SUPABASE_URL o SUPABASE_KEY en .streamlit/secrets.toml."
            )
        st.session_state["supabase_client"] = create_client(url, key)
    return st.session_state["supabase_client"]


def load_records(client):
    """Lee filas con el token de la sesión; RLS limita las filas devueltas."""
    response = (
        client.table(TABLE)
        .select("*")
        .order("created_at", desc=True)
        .execute()
    )
    return response.data or []


PDF_SECTIONS = [
    ("Identificación y contacto", [
        ("rut", "RUT"), ("nombres", "Nombres"),
        ("apellido_paterno", "Apellido paterno"), ("apellido_materno", "Apellido materno"),
        ("fecha_nacimiento", "Fecha de nacimiento"), ("edad", "Edad"),
        ("sexo", "Sexo"), ("comuna", "Comuna"), ("direccion", "Dirección"),
        ("telefono", "Teléfono"), ("prevision_salud", "Previsión de salud"),
        ("tramo_rsh", "Tramo RSH"),
    ]),
    ("Contexto social y red de apoyo", [
        ("vive_solo", "Vive solo/a"), ("red_apoyo", "Red de apoyo"),
        ("efam", "EFAM"), ("escala_sociofamiliar", "Escala sociofamiliar"),
        ("clasificacion_social", "Clasificación social"),
    ]),
    ("Evaluación funcional, cognitiva y emocional", [
        ("barthel_puntaje", "Barthel · puntaje"), ("barthel_grado", "Barthel · grado"),
        ("mmse_puntaje", "MMSE · puntaje"), ("mmse_interpretacion", "MMSE · interpretación"),
        ("pfeiffer_errores", "Pfeiffer · errores"), ("pfeiffer_interpretacion", "Pfeiffer · interpretación"),
        ("yesavage_puntaje", "Yesavage · puntaje"), ("yesavage_interpretacion", "Yesavage · interpretación"),
    ]),
    ("Salud y cuidados", [
        ("peso_kg", "Peso (kg)"), ("talla_m", "Talla (m)"), ("imc", "IMC"),
        ("diagnostico_principal", "Diagnóstico principal"),
        ("n_medicamentos", "Número de medicamentos"), ("polifarmacia", "Polifarmacia"),
        ("hospitalizaciones_ultimo_ano", "Hospitalizaciones último año"),
        ("caidas_ultimo_ano", "Caídas último año"),
    ]),
    ("Seguimiento y gestión", [
        ("fecha_evaluacion", "Fecha de evaluación"),
        ("profesional_evaluador", "Profesional evaluador"),
        ("programa_centro", "Programa / centro"), ("derivacion", "Derivación"),
        ("observaciones", "Observaciones"),
    ]),
]


def build_record_pdf(record):
    """Crea un PDF de una ficha que ya fue autorizada por Supabase RLS."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    buffer = BytesIO()
    petrol = colors.HexColor("#174b59")
    sage = colors.HexColor("#6f9987")
    paper = colors.HexColor("#f7f6f1")
    ink = colors.HexColor("#193b48")
    muted = colors.HexColor("#617579")
    doc = SimpleDocTemplate(
        buffer, pagesize=A4, rightMargin=18 * mm, leftMargin=18 * mm,
        topMargin=19 * mm, bottomMargin=20 * mm,
        title="Ficha de registro y seguimiento de persona mayor",
        author="Registro y seguimiento de personas mayores",
    )
    base = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "HospitalTitle", parent=base["Title"], fontName="Helvetica-Bold",
        fontSize=17, leading=21, textColor=petrol, alignment=0, spaceAfter=4,
    )
    sub_style = ParagraphStyle(
        "HospitalSub", parent=base["Normal"], fontSize=9, leading=13,
        textColor=muted, spaceAfter=8,
    )
    section_style = ParagraphStyle(
        "HospitalSection", parent=base["Heading3"], fontName="Helvetica-Bold",
        fontSize=10, leading=13, textColor=petrol, spaceBefore=8, spaceAfter=5,
    )
    label_style = ParagraphStyle(
        "HospitalLabel", parent=base["Normal"], fontName="Helvetica-Bold",
        fontSize=8, leading=11, textColor=muted,
    )
    value_style = ParagraphStyle(
        "HospitalValue", parent=base["Normal"], fontSize=8.5,
        leading=12, textColor=ink, wordWrap="CJK",
    )
    person_name = " ".join(str(record.get(k) or "").strip() for k in ("nombres", "apellido_paterno", "apellido_materno")).strip()
    person_name = person_name or "Ficha sin nombre registrado"
    record_id = str(record.get("id") or "")
    story = [
        Paragraph("REGISTRO Y SEGUIMIENTO · PERSONAS MAYORES", sub_style),
        Paragraph(escape(person_name), title_style),
        Paragraph(
            "Ficha de atención · Código: " + escape(record_id[:12] or "sin código")
            + " · Evaluación: " + escape(str(record.get("fecha_evaluacion") or "Sin fecha")),
            sub_style,
        ),
    ]
    for section_title, fields in PDF_SECTIONS:
        rows = []
        for field, label in fields:
            value = record.get(field)
            if value is None or not str(value).strip():
                continue
            display_value = "<br/>".join(
                escape(line) for line in str(value).replace("\r\n", "\n").replace("\r", "\n").split("\n")
            )
            rows.append([Paragraph(escape(label), label_style), Paragraph(display_value, value_style)])
        if not rows:
            continue
        story.append(Paragraph(escape(section_title), section_style))
        table = Table(rows, colWidths=[50 * mm, 122 * mm], hAlign="LEFT", repeatRows=0)
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), colors.white),
            ("ROWBACKGROUNDS", (0, 0), (-1, -1), [colors.white, paper]),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ("RIGHTPADDING", (0, 0), (-1, -1), 8),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ("LINEBELOW", (0, 0), (-1, -1), .35, colors.HexColor("#e4ebe6")),
            ("LINEBEFORE", (0, 0), (0, -1), 2, sage),
        ]))
        story.extend([table, Spacer(1, 3 * mm)])

    def footer(canvas, document):
        canvas.saveState()
        width, _ = A4
        canvas.setStrokeColor(colors.HexColor("#dfe7e3"))
        canvas.line(18 * mm, 15 * mm, width - 18 * mm, 15 * mm)
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(muted)
        canvas.drawString(18 * mm, 10 * mm, "Documento de uso restringido · resguardar según protocolos de la institución")
        canvas.drawRightString(width - 18 * mm, 10 * mm, f"Página {document.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buffer.getvalue()


def render_record_pdf_library(records):
    """Ofrece PDF solo para las fichas visibles bajo Auth + RLS de la sesión."""
    st.markdown('<div class="section-label">Archivo del equipo</div>', unsafe_allow_html=True)
    st.markdown("## Descargar una ficha")
    eligible = [row for row in records if row.get("id")]
    if not eligible:
        st.info("No hay fichas disponibles para esta cuenta.")
        return

    labels = {}
    for row in eligible:
        name = " ".join(str(row.get(k) or "").strip() for k in ("nombres", "apellido_paterno")).strip()
        comuna = str(row.get("comuna") or "Sin comuna")
        eval_date = str(row.get("fecha_evaluacion") or "Sin fecha")
        labels[str(row["id"])] = f"{name or 'Sin nombre'} · {comuna} · {eval_date}"

    selected_id = st.selectbox(
        "Ficha autorizada para tu cuenta",
        options=[str(row["id"]) for row in eligible],
        format_func=lambda value: labels.get(value, "Ficha"),
        key="pdf_record_picker",
    )
    record = next(row for row in eligible if str(row["id"]) == selected_id)
    st.info("El PDF contiene datos identificatorios y de salud. Guárdalo únicamente en un espacio autorizado por tu institución.")
    try:
        pdf_bytes = build_record_pdf(record)
    except ModuleNotFoundError:
        st.error("La descarga PDF requiere la dependencia ReportLab. Instálala con las dependencias del proyecto y vuelve a abrir la app.")
        return
    except Exception:
        st.error("No se pudo preparar el PDF de esta ficha.")
        return

    filename_base = re.sub(r"[^A-Za-z0-9_-]+", "", str(selected_id))[:12] or "registro"
    st.download_button(
        "Descargar ficha en PDF",
        data=pdf_bytes,
        file_name=f"ficha_{filename_base}.pdf",
        mime="application/pdf",
        type="primary",
        key=f"download_pdf_{selected_id}",
    )


def render_my_records(client, records, profile, is_admin):
    """Muestra cartera del profesional o todas las asignaciones a administración."""
    st.markdown('<div class="section-label">Cartera de atención</div>', unsafe_allow_html=True)
    st.markdown("## Fichas y asignaciones" if is_admin else "## Mis fichas")
    if is_admin:
        st.caption("Como administrador ves todas las fichas. La columna Profesional a cargo muestra a quién se asignó cada una.")
        try:
            staff = (
                client.table("staff_profiles")
                .select("user_id,display_name")
                .execute()
                .data
                or []
            )
            staff_names = {str(row["user_id"]): row["display_name"] for row in staff}
        except Exception:
            staff_names = {}
            st.warning("No se pudo consultar el nombre de todos los profesionales asignados.")
    else:
        staff_names = {str(profile["user_id"]): profile.get("display_name") or "Tu cuenta"}
    frame = pd.DataFrame(records)
    columns = [c for c in ["nombres", "apellido_paterno", "comuna", "fecha_evaluacion", "derivacion"] if c in frame]
    if not columns:
        st.info("No hay fichas disponibles para esta cuenta.")
        return
    assigned_count = len(frame)
    if is_admin:
        st.info(f"Hay {assigned_count} fichas visibles para administración. Revisa la columna **Profesional a cargo** para confirmar cada asignación.")
    elif assigned_count == 1:
        st.success("Tienes 1 ficha asignada a tu cuenta. Puedes revisarla en esta sección.")
    else:
        st.success(f"Tienes {assigned_count} fichas asignadas a tu cuenta. Puedes revisarlas en esta sección.")
    labels = {
        "nombres": "Nombres", "apellido_paterno": "Apellido paterno",
        "comuna": "Comuna", "fecha_evaluacion": "Evaluación", "derivacion": "Derivación clínica",
    }
    visible = frame[columns].rename(columns=labels).fillna("")
    if "es_demo" in frame.columns:
        visible.insert(0, "Tipo de ficha", frame["es_demo"].fillna(False).map(
            lambda is_demo: "DEMO · dato ficticio" if bool(is_demo) else "Registro"
        ).to_list())
    if "assigned_to" in frame.columns:
        visible["Profesional asignado"] = frame["assigned_to"].map(
            lambda user_id: staff_names.get(str(user_id), "Sin asignar") if pd.notna(user_id) and str(user_id).strip() else "Sin asignar"
        ).to_list()
    search = st.text_input("Buscar por nombre o comuna", key="my_records_search").strip().casefold()
    if search:
        mask = visible.astype(str).apply(lambda col: col.str.casefold().str.contains(search, regex=False)).any(axis=1)
        visible = visible[mask]
    st.markdown(f"**{len(visible)} fichas** en esta vista")
    st.dataframe(visible, use_container_width=True, hide_index=True)


def render_password_recovery_bridge():
    """Maneja enlaces de invitación y recuperación Supabase en formato hash o PKCE."""
    supabase_url = st.secrets.get("SUPABASE_URL", "").strip()
    anon_key = st.secrets.get("SUPABASE_KEY", "").strip()
    if not supabase_url or not anon_key:
        return

    # Nunca exponer accidentalmente una clave administrativa en el navegador.
    if anon_key.startswith("sb_secret_"):
        st.error("La recuperación requiere una clave pública anon/publishable, no una clave secreta.")
        return
    if not anon_key.startswith("sb_publishable_"):
        try:
            payload = anon_key.split(".")[1]
            payload += "=" * (-len(payload) % 4)
            if json.loads(base64.urlsafe_b64decode(payload)).get("role") != "anon":
                st.error("La recuperación requiere una clave pública anon/publishable, no una clave administrativa.")
                return
        except Exception:
            st.error("No se pudo comprobar que SUPABASE_KEY sea una clave pública anon/publishable.")
            return

    html = f"""
    <script type="module">
      const frame = window.frameElement;
      const parentWindow = window.parent;
      const queryParams = new URLSearchParams(parentWindow.location.search || "");
      const authCode = queryParams.get("code");
      const hash = parentWindow.location.hash || "";
      const params = new URLSearchParams(hash.replace(/^#/, ""));
      const authType = params.get("type") || "";
      const isInvitation = authType === "invite" || authType === "signup";
      const isPasswordSetup = isInvitation || authType === "recovery" || Boolean(authCode);
      if (!isPasswordSetup) {{
        if (frame) frame.style.height = "0px";
      }} else {{
        if (frame) frame.style.height = "620px";
        const accessToken = params.get("access_token");
        const refreshToken = params.get("refresh_token");
        // Quita el código o los tokens de la barra de direcciones al conservarlos en memoria.
        parentWindow.history.replaceState(null, "", parentWindow.location.pathname);
        document.body.innerHTML = `
          <style>
            * {{ box-sizing: border-box; }}
            body {{ margin:0; background:#f4f6f8; color:#202b36; font-family:Inter,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif; }}
            .shell {{ max-width:700px; margin:22px auto; padding:0 18px; }}
            .brand {{ display:flex; align-items:center; gap:12px; margin:0 0 18px 4px; }}
            .brand-mark {{ width:42px; height:42px; border-radius:13px; display:grid; place-items:center; background:#c7354b; color:#fff; font-weight:800; letter-spacing:.04em; }}
            .brand-kicker {{ color:#6e7781; font-size:11px; font-weight:700; letter-spacing:.12em; text-transform:uppercase; }}
            .brand-name {{ margin-top:3px; font-size:17px; font-weight:700; }}
            .card {{ background:#fff; border:1px solid #e4e8ed; border-radius:18px; padding:30px; box-shadow:0 12px 34px rgba(25,39,52,.08); }}
            .eyebrow {{ color:#b82e44; font-size:12px; font-weight:800; letter-spacing:.1em; text-transform:uppercase; }}
            h1 {{ margin:10px 0 8px; font-size:27px; line-height:1.2; }}
            .intro {{ margin:0 0 22px; color:#596573; line-height:1.55; }}
            .privacy {{ padding:12px 14px; margin:0 0 22px; border-radius:10px; background:#f6f8fa; color:#56616d; font-size:13px; line-height:1.5; }}
            label {{ display:block; margin:16px 0 7px; font-size:14px; font-weight:700; }}
            .field {{ display:flex; border:1px solid #ccd3db; border-radius:10px; overflow:hidden; background:#fff; }}
            .field:focus-within {{ border-color:#c7354b; box-shadow:0 0 0 3px rgba(199,53,75,.12); }}
            input {{ min-width:0; flex:1; padding:12px 13px; border:0; outline:0; font:inherit; font-size:15px; }}
            .toggle {{ padding:0 13px; border:0; background:#fff; color:#515e6b; font-size:13px; font-weight:700; cursor:pointer; }}
            .rules {{ display:flex; flex-wrap:wrap; gap:8px 16px; margin:12px 0 18px; padding:0; list-style:none; color:#6b7682; font-size:12px; }}
            .rules li::before {{ content:"○"; margin-right:6px; color:#8b96a1; }}
            .rules li.valid {{ color:#18794e; }}
            .rules li.valid::before {{ content:"✓"; color:#18794e; font-weight:800; }}
            .save {{ width:100%; margin-top:20px; padding:13px 18px; border:0; border-radius:10px; background:#c7354b; color:#fff; font:inherit; font-size:15px; font-weight:750; cursor:pointer; }}
            .save:hover {{ background:#ad2c40; }}
            .save:disabled {{ cursor:wait; opacity:.65; }}
            .status {{ min-height:22px; margin:13px 0 0; color:#a12a3e; font-size:13px; line-height:1.45; }}
            .success {{ padding:18px; border:1px solid #b9e2ce; border-radius:12px; background:#f0faf4; color:#17633f; }}
            .success h2 {{ margin:0 0 7px; font-size:20px; }}
            .success p {{ margin:0 0 16px; line-height:1.5; }}
            .back {{ padding:11px 16px; border:0; border-radius:9px; background:#176b46; color:#fff; font:inherit; font-weight:700; cursor:pointer; }}
            .foot {{ margin:16px 4px 0; color:#717c88; text-align:center; font-size:12px; }}
            @media (max-width:520px) {{ .shell {{ margin:10px auto; padding:0 10px; }} .card {{ padding:22px 18px; }} h1 {{ font-size:23px; }} }}
          </style>
          <div class="shell">
            <header class="brand"><div class="brand-mark">PM</div><div><div class="brand-kicker">Registro y seguimiento</div><div class="brand-name">Personas mayores</div></div></header>
            <main class="card">
              <div class="eyebrow" id="authEyebrow">Acceso seguro</div>
              <h1 id="authHeading">Crear una contraseña</h1>
              <p class="intro" id="authIntro">Elige una clave personal para ingresar a tu cuenta del sistema.</p>
              <div class="privacy">Por seguridad, tu contraseña es privada. El administrador del sistema no puede verla.</div>
              <section id="formArea">
                <label for="pw1">Nueva contraseña</label>
                <div class="field"><input id="pw1" type="password" autocomplete="new-password" placeholder="Escribe tu nueva contraseña"><button class="toggle" type="button" data-target="pw1">Mostrar</button></div>
                <ul class="rules"><li id="ruleLength">Al menos 8 caracteres</li><li id="ruleMix">Incluye letras y números</li></ul>
                <label for="pw2">Confirmar contraseña</label>
                <div class="field"><input id="pw2" type="password" autocomplete="new-password" placeholder="Vuelve a escribirla"><button class="toggle" type="button" data-target="pw2">Mostrar</button></div>
                <button id="save" class="save" type="button">Guardar contraseña</button>
                <p id="status" class="status" role="status" aria-live="polite"></p>
              </section>
              <section id="successArea" class="success" hidden><h2 id="successHeading">Contraseña guardada</h2><p id="successText">Ya puedes ingresar usando tu nueva clave.</p><button id="back" class="back" type="button">Ir al inicio de sesión</button></section>
            </main>
            <p class="foot">No compartas tu contraseña ni el enlace de recuperación.</p>
          </div>`;

        const status = document.getElementById("status");
        const button = document.getElementById("save");
        if (isInvitation) {{
          document.getElementById("authEyebrow").textContent = "Activación de cuenta profesional";
          document.getElementById("authHeading").textContent = "Crea tu contraseña";
          document.getElementById("authIntro").textContent = "Elige una contraseña personal para activar tu acceso al sistema.";
          document.getElementById("successHeading").textContent = "Cuenta activada";
          document.getElementById("successText").textContent = "Tu contraseña quedó guardada. Ya puedes iniciar sesión.";
        }} else {{
          document.getElementById("authEyebrow").textContent = "Recuperación segura de acceso";
          document.getElementById("authHeading").textContent = "Crear una contraseña nueva";
          document.getElementById("authIntro").textContent = "Elige una clave personal para ingresar a tu cuenta del sistema.";
          document.getElementById("successHeading").textContent = "Contraseña actualizada";
          document.getElementById("successText").textContent = "Ya puedes ingresar usando tu nueva clave.";
        }}
        if (!authCode && (!accessToken || !refreshToken)) {{
          status.textContent = "Este enlace no es válido o ya venció. Solicita uno nuevo desde la pantalla de inicio.";
          button.disabled = true;
        }} else {{
          try {{
            const {{ createClient }} = await import("https://esm.sh/@supabase/supabase-js@2");
            const supabase = createClient({json.dumps(supabase_url)}, {json.dumps(anon_key)}, {{
              auth: {{ autoRefreshToken: false, persistSession: false, detectSessionInUrl: false }}
            }});
            let sessionError;
            if (authCode) {{
              const {{ error }} = await supabase.auth.exchangeCodeForSession(authCode);
              sessionError = error;
            }} else {{
              const {{ error }} = await supabase.auth.setSession({{
                access_token: accessToken,
                refresh_token: refreshToken
              }});
              sessionError = error;
            }}
            if (sessionError) throw sessionError;
            const firstInput = document.getElementById("pw1");
            const secondInput = document.getElementById("pw2");
            const ruleLength = document.getElementById("ruleLength");
            const ruleMix = document.getElementById("ruleMix");
            const status = document.getElementById("status");
            const updateRules = () => {{
              ruleLength.classList.toggle("valid", firstInput.value.length >= 8);
              ruleMix.classList.toggle("valid", /[A-Za-z]/.test(firstInput.value) && /[0-9]/.test(firstInput.value));
            }};
            firstInput.addEventListener("input", updateRules);
            document.querySelectorAll(".toggle").forEach(toggle => {{
              toggle.addEventListener("click", () => {{
                const input = document.getElementById(toggle.dataset.target);
                input.type = input.type === "password" ? "text" : "password";
                toggle.textContent = input.type === "password" ? "Mostrar" : "Ocultar";
              }});
            }});
            button.addEventListener("click", async () => {{
              const first = firstInput.value;
              const second = secondInput.value;
              if (first.length < 8) {{ status.textContent = "La contraseña debe tener al menos 8 caracteres."; firstInput.focus(); return; }}
              if (!(/[A-Za-z]/.test(first) && /[0-9]/.test(first))) {{ status.textContent = "Agrega al menos una letra y un número."; firstInput.focus(); return; }}
              if (first !== second) {{ status.textContent = "Las contraseñas no coinciden. Revísalas e inténtalo de nuevo."; secondInput.focus(); return; }}
              button.disabled = true;
              status.textContent = "Guardando…";
              const {{ error }} = await supabase.auth.updateUser({{ password: first }});
              if (error) {{
                status.textContent = "No se pudo guardar la clave. El enlace puede haber vencido; solicita uno nuevo e inténtalo otra vez.";
                button.disabled = false;
                return;
              }}
              document.getElementById("formArea").hidden = true;
              document.getElementById("successArea").hidden = false;
              document.getElementById("back").addEventListener("click", () => {{
                parentWindow.location.href = parentWindow.location.origin + parentWindow.location.pathname;
              }});
            }});
          }} catch (error) {{
            status.textContent = "No se pudo validar el enlace. Solicita un correo de recuperación nuevo.";
            button.disabled = true;
          }}
        }}
      }}
    </script>
    """
    components.html(html, height=1, scrolling=False)


def render_login(client):
    st.title("Registro y seguimiento de personas mayores")
    st.caption("Inicia sesión con la cuenta que te habilitó la administración del sistema.")

    # Inputs fora de st.form para que el correo esté disponible también
    # para el botón de recuperación, sin intentar iniciar sesión primero.
    email = st.text_input("Correo electrónico", key="login_email")
    password = st.text_input("Contraseña", type="password", key="login_password")
    submitted = st.button("Iniciar sesión", type="primary")

    if st.button("¿Olvidaste tu contraseña?"):
        email = st.session_state.get("login_email", "").strip()
        if not email:
            st.warning("Escribe primero tu correo electrónico.")
        else:
            redirect_to = st.secrets.get("APP_URL", "http://localhost:8502").strip()
            try:
                supabase_url = st.secrets.get("SUPABASE_URL", "").strip()
                anon_key = st.secrets.get("SUPABASE_KEY", "").strip()
                recovery_client = create_client(
                    supabase_url,
                    anon_key,
                    options=ClientOptions(
                        flow_type="implicit",
                        auto_refresh_token=False,
                        persist_session=False,
                    ),
                )
                recovery_client.auth.reset_password_for_email(
                    email,
                    {"redirect_to": redirect_to},
                )
                st.success("Si el correo está registrado, recibirás un enlace para cambiar la contraseña.")
            except Exception:
                st.error("No se pudo enviar el correo. Revisa la configuración de autenticación de Supabase.")

    with st.expander("¿Te invitaron? Cómo crear tu contraseña"):
        st.write(
            "Abre el correo de invitación de Supabase y pulsa el enlace. "
            "Al volver a esta aplicación aparecerá el formulario para crear tu contraseña personal."
        )
        st.caption(
            "Si el enlace venció o ya no lo encuentras, pídele a administración que envíe una invitación nueva. "
            "No compartas tu contraseña ni el enlace."
        )

    if not submitted:
        return

    try:
        response = client.auth.sign_in_with_password(
            {"email": email.strip(), "password": password}
        )
        if not response.user:
            st.error("No se pudo validar la cuenta.")
            return

        user_id = str(response.user.id)
        profiles = (
            client.table("staff_profiles")
            .select("user_id,display_name,role,active")
            .eq("user_id", user_id)
            .limit(1)
            .execute()
            .data
            or []
        )
        if not profiles or not profiles[0].get("active"):
            client.auth.sign_out()
            st.error("La cuenta no está habilitada. Contacta al administrador.")
            return

        st.session_state["auth_user_id"] = user_id
        st.rerun()
    except Exception:
        st.error(
            "No se pudo iniciar sesión. Revisa el correo y la contraseña, "
            "y confirma que el administrador haya habilitado tu cuenta."
        )


def clean_text(value):
    value = str(value or "").strip()
    return value or None


def parse_number(value, kind, label, errors):
    value = str(value or "").strip()
    if not value:
        return None
    try:
        number = float(value.replace(",", "."))
        return int(number) if kind == "int" else number
    except ValueError:
        errors.append(f"{label}: ingresa un número válido.")
        return None


def parse_date(value, label, errors):
    value = str(value or "").strip()
    if not value:
        return None
    parsed = pd.to_datetime(value, format="%Y-%m-%d", errors="coerce")
    if pd.isna(parsed):
        errors.append(f"{label}: usa el formato AAAA-MM-DD, por ejemplo 1950-04-23.")
        return None
    return parsed.date().isoformat()


def has_any(value, words):
    text = str(value or "").strip().lower()
    return any(word in text for word in words)


def yes_value(value):
    return has_any(value, ["sí", "si", "yes", "verdadero", "true"])


def make_risk_flags(frame):
    """Crea indicadores descriptivos a partir de las interpretaciones ingresadas.

    Las escalas se consideran alteradas según el texto de interpretación guardado;
    el panel no calcula diagnósticos ni aplica puntos de corte clínicos.
    """
    df = frame.copy()
    df["riesgo_vive_solo"] = df.get("vive_solo", "").apply(yes_value)
    df["riesgo_polifarmacia"] = df.get("polifarmacia", "").apply(yes_value)
    df["riesgo_caidas"] = pd.to_numeric(
        df.get("caidas_ultimo_ano", 0), errors="coerce"
    ).fillna(0).gt(0)
    df["riesgo_hospitalizacion"] = pd.to_numeric(
        df.get("hospitalizaciones_ultimo_ano", 0), errors="coerce"
    ).fillna(0).gt(0)
    df["riesgo_barthel"] = df.get("barthel_grado", "").apply(
        lambda x: has_any(x, ["dependencia"])
    )
    df["riesgo_mmse"] = df.get("mmse_interpretacion", "").apply(
        lambda x: has_any(x, ["alterad", "deterior", "déficit", "deficit", "bajo"])
    )
    df["riesgo_pfeiffer"] = df.get("pfeiffer_interpretacion", "").apply(
        lambda x: has_any(x, ["alterad", "deterior", "déficit", "deficit", "bajo"])
    )
    df["riesgo_yesavage"] = df.get("yesavage_interpretacion", "").apply(
        lambda x: has_any(x, ["positivo", "sugiere", "depres", "riesgo"])
    )
    df["riesgo_social"] = df.get("clasificacion_social", "").apply(
        lambda x: has_any(x, ["riesgo", "alto", "vulnerab", "severo"])
    )
    flag_columns = [
        "riesgo_vive_solo", "riesgo_polifarmacia", "riesgo_caidas",
        "riesgo_hospitalizacion", "riesgo_barthel", "riesgo_mmse",
        "riesgo_pfeiffer", "riesgo_yesavage", "riesgo_social",
    ]
    df["factores_riesgo"] = df[flag_columns].sum(axis=1)
    return df


def ollama_followup_summary(summary):
    """Pide una explicación local usando solo conteos agregados, nunca filas."""
    prompt = (
        "Eres un asistente de apoyo administrativo para seguimiento de personas mayores. "
        "Resume los conteos agregados en español claro, en 3 a 5 frases. "
        "No diagnostiques, no inventes causas ni recomendaciones clínicas. "
        "Explica que los casos requieren revisión del equipo. Datos agregados: "
        + json.dumps(summary, ensure_ascii=False)
    )
    payload = json.dumps({
        "model": "qwen2.5-coder:3b",
        "prompt": prompt,
        "stream": False,
        "options": {"temperature": 0.2},
    }).encode("utf-8")
    request = urllib.request.Request(
        "http://127.0.0.1:11434/api/generate",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            result = json.loads(response.read().decode("utf-8"))
        text = str(result.get("response", "")).strip()
        return text or None
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError):
        return None


def render_followup_assistant(frame):
    """Asistente inicial de solo lectura sobre filas ya autorizadas por RLS."""
    st.subheader("Asistente de seguimiento")
    st.caption(
        "Ayuda a ordenar revisiones. Trabaja con los filtros activos y no modifica fichas "
        "ni entrega diagnósticos."
    )
    task = st.radio(
        "¿Qué necesitas revisar?",
        ["Resumen de seguimiento", "Fichas incompletas", "Casos con 3 o más factores configurados"],
        horizontal=True,
    )

    if task == "Fichas incompletas":
        required = [
            ("nombres", "Nombres"),
            ("apellido_paterno", "Apellido paterno"),
            ("comuna", "Comuna"),
            ("telefono", "Teléfono"),
            ("fecha_evaluacion", "Fecha de evaluación"),
            ("profesional_evaluador", "Profesional evaluador"),
        ]
        rows = []
        for _, record in frame.iterrows():
            def visible_value(column, fallback):
                value = record.get(column)
                if pd.isna(value) or not str(value).strip():
                    return fallback
                return str(value).strip()

            missing = [
                label for column, label in required
                if column not in frame.columns or pd.isna(record.get(column))
                or not str(record.get(column) or "").strip()
            ]
            if missing:
                rows.append({
                    "Nombre": " ".join(
                        value for value in [visible_value("nombres", ""), visible_value("apellido_paterno", "")]
                        if value
                    ) or "Sin nombre",
                    "Comuna": visible_value("comuna", "Sin comuna"),
                    "Campos pendientes": ", ".join(missing),
                })
        if rows:
            st.warning(f"Hay {len(rows)} ficha(s) con uno o más campos pendientes.")
            st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
        else:
            st.success("No hay campos pendientes en los registros de este panel.")
        return

    data = make_risk_flags(frame)
    review = data[data["factores_riesgo"] >= 3].copy()
    if task == "Casos con 3 o más factores configurados":
        st.caption(
            "Este criterio reproduce la alerta descriptiva del dashboard; no es una "
            "clasificación clínica ni determina prioridad de atención."
        )
        if review.empty:
            st.success("No hay registros que cumplan este criterio en el panel filtrado.")
        else:
            cols = [c for c in ["nombres", "apellido_paterno", "comuna", "factores_riesgo"] if c in review.columns]
            st.dataframe(
                review[cols].rename(columns={
                    "nombres": "Nombres", "apellido_paterno": "Apellido paterno",
                    "comuna": "Comuna", "factores_riesgo": "Factores configurados",
                }).sort_values("Factores configurados", ascending=False),
                use_container_width=True,
                hide_index=True,
            )
        return

    created = pd.to_datetime(frame.get("created_at", pd.Series(dtype="object")), errors="coerce", utc=True)
    cutoff = pd.Timestamp.now(tz="UTC") - pd.Timedelta(days=7)
    new_last_week = int(created.ge(cutoff).sum())
    required_fields = ["nombres", "apellido_paterno", "comuna", "telefono", "fecha_evaluacion", "profesional_evaluador"]
    incomplete_count = 0
    for _, record in frame.iterrows():
        if any(
            column not in frame.columns or pd.isna(record.get(column))
            or not str(record.get(column) or "").strip()
            for column in required_fields
        ):
            incomplete_count += 1
    summary = {
        "registros_visibles_con_filtros_actuales": int(len(frame)),
        "registros_creados_en_ultimos_7_dias": new_last_week,
        "fichas_con_campos_pendientes": incomplete_count,
        "registros_con_3_o_mas_factores_configurados": int(len(review)),
    }
    st.write(f"**Registros visibles:** {summary['registros_visibles_con_filtros_actuales']}")
    st.write(f"**Ingresados en los últimos 7 días:** {new_last_week}")
    st.write(f"**Fichas con campos pendientes:** {incomplete_count}")
    st.write(f"**Registros que cumplen el criterio de revisión:** {len(review)}")
    st.caption("La explicación con IA local recibe únicamente estos conteos, no nombres, RUT, teléfonos ni fichas individuales.")
    if st.button("Generar explicación con IA local", type="primary"):
        explanation = ollama_followup_summary(summary)
        if explanation:
            st.info(explanation)
        else:
            st.warning(
                "No se pudo conectar con Ollama en este equipo. Los conteos anteriores "
                "siguen disponibles; para generar el texto, Ollama debe estar abierto "
                "con el modelo qwen2.5-coder:3b instalado."
            )


def pct(series):
    if len(series) == 0:
        return 0.0
    return float(series.fillna(False).astype(bool).mean() * 100)


def chart_counts(frame, column, title):
    if column not in frame.columns:
        st.info(f"No se encontró el campo {column}.")
        return
    values = frame[column].fillna("Sin información").replace("", "Sin información")
    counts = values.value_counts().rename_axis("Categoría").reset_index(name="Personas")
    if counts.empty:
        st.info("Todavía no hay datos para este gráfico.")
        return
    fig = px.bar(
        counts, x="Categoría", y="Personas", text="Personas",
        color_discrete_sequence=["#527b83"],
    )
    fig.update_traces(textposition="outside", marker_line_width=0)
    fig.update_layout(
        title=dict(text=title, font=dict(size=15, color="#193b48")),
        showlegend=False, xaxis_title=None, yaxis_title=None,
        paper_bgcolor="white", plot_bgcolor="white",
        font=dict(family="Arial, sans-serif", color="#617579", size=11),
        margin=dict(l=12, r=18, t=48, b=16), height=300,
        xaxis=dict(showgrid=False, zeroline=False),
        yaxis=dict(showgrid=True, gridcolor="#edf0e9", zeroline=False),
    )
    st.plotly_chart(fig, use_container_width=True)


def render_entry_form(client, user_id, is_admin):
    st.subheader("Ingresar una evaluación")
    st.caption("Los campos numéricos y las fechas son opcionales. Fechas: AAAA-MM-DD.")

    assigned_to = user_id
    if is_admin:
        try:
            active_staff = (
                client.table("staff_profiles")
                .select("user_id,display_name,role")
                .eq("active", True)
                .order("display_name")
                .execute()
                .data
                or []
            )
        except Exception:
            st.error("No se pudo cargar la lista de profesionales.")
            return

        if not active_staff:
            st.warning("Primero agrega profesionales habilitados en Supabase.")
            return

        labels = {
            row["user_id"]: f'{row.get("display_name") or "Sin nombre"} · {row["role"]}'
            for row in active_staff
        }
        assigned_to = st.selectbox(
            "Asignar ficha a",
            options=[row["user_id"] for row in active_staff],
            format_func=lambda value: labels.get(value, value),
        )

    with st.form("form_nuevo_registro", clear_on_submit=True):
        c1, c2, c3 = st.columns(3)
        with c1:
            rut = st.text_input("RUT (usar DEMO si es ficticio)")
            nombres = st.text_input("Nombres *")
            apellido_paterno = st.text_input("Apellido paterno *")
            apellido_materno = st.text_input("Apellido materno")
            fecha_nacimiento = st.text_input("Fecha de nacimiento (AAAA-MM-DD)")
            edad = st.text_input("Edad")
            sexo = st.text_input("Sexo")
            comuna = st.text_input("Comuna")
            direccion = st.text_input("Dirección")
            telefono = st.text_input("Teléfono")
            prevision_salud = st.text_input("Previsión de salud")
            tramo_rsh = st.text_input("Tramo RSH")
            vive_solo = st.selectbox("¿Vive solo/a?", ["", "Sí", "No"])
            red_apoyo = st.text_input("Red de apoyo")
            efam = st.text_input("EFAM")
        with c2:
            barthel_puntaje = st.text_input("Barthel: puntaje")
            barthel_grado = st.text_input("Barthel: grado")
            mmse_puntaje = st.text_input("MMSE: puntaje")
            mmse_interpretacion = st.text_input("MMSE: interpretación")
            pfeiffer_errores = st.text_input("Pfeiffer: errores")
            pfeiffer_interpretacion = st.text_input("Pfeiffer: interpretación")
            yesavage_puntaje = st.text_input("Yesavage: puntaje")
            yesavage_interpretacion = st.text_input("Yesavage: interpretación")
            peso_kg = st.text_input("Peso (kg)")
            talla_m = st.text_input("Talla (m)")
            imc = st.text_input("IMC")
            diagnostico_principal = st.text_input("Diagnóstico principal")
            n_medicamentos = st.text_input("Número de medicamentos")
            polifarmacia = st.selectbox("Polifarmacia", ["", "Sí", "No"])
        with c3:
            hospitalizaciones_ultimo_ano = st.text_input("Hospitalizaciones último año")
            caidas_ultimo_ano = st.text_input("Caídas último año")
            escala_sociofamiliar = st.text_input("Escala sociofamiliar")
            clasificacion_social = st.text_input("Clasificación social")
            fecha_evaluacion = st.text_input("Fecha de evaluación (AAAA-MM-DD)")
            profesional_evaluador = st.text_input("Profesional evaluador")
            programa_centro = st.text_input("Programa / centro")
            derivacion = st.text_input("Derivación")
            observaciones = st.text_area("Observaciones")

        submitted = st.form_submit_button("Guardar registro", type="primary")

    if not submitted:
        return

    if not nombres.strip() or not apellido_paterno.strip():
        st.error("Completa Nombres y Apellido paterno, marcados con *.")
        return

    raw = {
        "rut": rut, "nombres": nombres, "apellido_paterno": apellido_paterno,
        "apellido_materno": apellido_materno, "fecha_nacimiento": fecha_nacimiento,
        "edad": edad, "sexo": sexo, "comuna": comuna, "direccion": direccion,
        "telefono": telefono, "prevision_salud": prevision_salud, "tramo_rsh": tramo_rsh,
        "vive_solo": vive_solo, "red_apoyo": red_apoyo, "efam": efam,
        "barthel_puntaje": barthel_puntaje, "barthel_grado": barthel_grado,
        "mmse_puntaje": mmse_puntaje, "mmse_interpretacion": mmse_interpretacion,
        "pfeiffer_errores": pfeiffer_errores,
        "pfeiffer_interpretacion": pfeiffer_interpretacion,
        "yesavage_puntaje": yesavage_puntaje,
        "yesavage_interpretacion": yesavage_interpretacion,
        "peso_kg": peso_kg, "talla_m": talla_m, "imc": imc,
        "diagnostico_principal": diagnostico_principal,
        "n_medicamentos": n_medicamentos,
        "polifarmacia": polifarmacia,
        "hospitalizaciones_ultimo_ano": hospitalizaciones_ultimo_ano,
        "caidas_ultimo_ano": caidas_ultimo_ano,
        "escala_sociofamiliar": escala_sociofamiliar,
        "clasificacion_social": clasificacion_social,
        "fecha_evaluacion": fecha_evaluacion,
        "profesional_evaluador": profesional_evaluador,
        "programa_centro": programa_centro, "derivacion": derivacion,
        "observaciones": observaciones,
    }
    payload = {column: clean_text(value) for column, value in raw.items() if column in TEXT_COLUMNS}
    payload["assigned_to"] = assigned_to
    errors = []
    for column in INTEGER_COLUMNS:
        payload[column] = parse_number(raw[column], "int", column, errors)
    for column in DECIMAL_COLUMNS:
        payload[column] = parse_number(raw[column], "decimal", column, errors)
    for column in DATE_COLUMNS:
        payload[column] = parse_date(raw[column], column, errors)

    if errors:
        for message in errors:
            st.error(message)
        return

    try:
        client.table(TABLE).insert(payload).execute()
        st.success("Registro guardado en Supabase.")
        st.rerun()
    except Exception as exc:
        st.error("No se pudo guardar el registro en Supabase.")
        st.code(str(exc))


def render_assignment_manager(client):
    """Permite a administración asignar fichas existentes sin mostrar datos clínicos."""
    st.subheader("Asignar fichas a profesionales")
    assignment_flash = st.session_state.pop("assignment_success", None)
    if assignment_flash:
        st.success(assignment_flash)
    try:
        records = (
            client.table(TABLE)
            .select("id,nombres,apellido_paterno,comuna,assigned_to")
            .order("created_at", desc=True)
            .execute()
            .data
            or []
        )
        staff = (
            client.table("staff_profiles")
            .select("user_id,display_name,role")
            .eq("active", True)
            .order("display_name")
            .execute()
            .data
            or []
        )
    except Exception:
        st.error("No se pudieron cargar las fichas o los profesionales activos.")
        return

    if not records:
        st.info("Todavía no hay fichas para asignar.")
        return
    if any(bool(row.get("es_demo")) for row in records):
        st.info("La lista incluye personas ficticias de demostración. No corresponden a pacientes reales.")
    if not staff:
        st.warning("Primero habilita al menos un profesional en Supabase.")
        return

    staff_names = {row["user_id"]: row["display_name"] for row in staff}
    record_labels = {}
    for row in records:
        person = " ".join(
            part for part in [row.get("nombres"), row.get("apellido_paterno")] if part
        ) or "Persona sin nombre"
        comuna = row.get("comuna") or "Comuna no indicada"
        current = staff_names.get(row.get("assigned_to"), "Sin asignar")
        record_labels[row["id"]] = f"{person} · {comuna} · Actual: {current}"

    selected_record = st.selectbox(
        "Ficha",
        options=[row["id"] for row in records],
        format_func=lambda value: record_labels.get(value, value),
    )
    staff_labels = {row["user_id"]: row["display_name"] for row in staff}
    selected_staff = st.selectbox(
        "Asignar a profesional",
        options=[row["user_id"] for row in staff],
        format_func=lambda value: staff_labels.get(value, value),
    )

    if st.button("Guardar asignación", type="primary"):
        try:
            response = (
                client.table(TABLE)
                .update({"assigned_to": selected_staff})
                .eq("id", selected_record)
                .select("id,assigned_to")
                .execute()
            )
            updated = response.data or []
            if not updated or updated[0].get("assigned_to") != selected_staff:
                st.error("No se confirmó el cambio. La ficha sigue sin asignarse; revisa los permisos y vuelve a intentar.")
                return
            person_name = record_labels.get(selected_record, "Ficha seleccionada").split(" · Actual:")[0]
            professional_name = staff_labels.get(selected_staff, "profesional")
            st.session_state["assignment_success"] = (
                f"Asignación guardada: {person_name} quedó asignada a {professional_name}."
            )
            st.rerun()
        except Exception as exc:
            st.error("No se pudo confirmar la asignación en Supabase. La ficha podría no haberse actualizado.")
            st.caption(f"Detalle técnico: {str(exc)[:240]}")

    current_assignments = [
        {
        "Paciente / persona mayor": " ".join(
                str(part).strip() for part in (row.get("nombres"), row.get("apellido_paterno"))
                if part
            ) or "Persona sin nombre",
            "Comuna": row.get("comuna") or "Comuna no indicada",
            "Profesional asignado": staff_names.get(row.get("assigned_to"), "Sin asignar"),
        }
        for row in records if row.get("assigned_to")
    ]
    st.markdown("### Asignaciones vigentes")
    if current_assignments:
        st.dataframe(pd.DataFrame(current_assignments), use_container_width=True, hide_index=True)
    else:
        st.info("Todavía no hay fichas asignadas. Al guardar una, aparecerá aquí.")


def render_encounter_log(client, records, user_id, profile, is_admin):
    """Historial longitudinal: cada atención se agrega a una ficha autorizada."""
    st.markdown('<div class="section-label">Continuidad de cuidados</div>', unsafe_allow_html=True)
    st.subheader("Atenciones e historial por persona")
    st.caption(
        "Cada atención queda asociada a una persona y a quien la registró. "
        "La derivación clínica y la asignación del profesional se muestran por separado."
    )

    assigned_records = [row for row in records if row.get("id")]
    if not assigned_records:
        st.info("No hay fichas disponibles para esta cuenta.")
        return
    if any(bool(row.get("es_demo")) for row in assigned_records):
        st.info("Esta ficha contiene datos ficticios de demostración. No registres aquí atenciones reales.")

    def patient_name(row):
        return " ".join(
            str(row.get(field) or "").strip()
            for field in ("nombres", "apellido_paterno", "apellido_materno")
            if str(row.get(field) or "").strip()
        ) or "Persona sin nombre"

    record_by_id = {str(row["id"]): row for row in assigned_records}
    labels = {
        str(row["id"]): f'{patient_name(row)} · {row.get("comuna") or "Comuna no indicada"}'
        for row in assigned_records
    }

    if not is_admin:
        st.markdown("### Registrar una atención")
        with st.form("encounter_entry_form", clear_on_submit=True):
            selected_record = st.selectbox(
                "Persona atendida",
                options=list(record_by_id),
                format_func=lambda value: labels.get(value, "Persona"),
            )
            visit_date = st.date_input("Fecha de atención", value=date.today())
            visit_type = st.selectbox(
                "Tipo de atención",
                ["Control", "Evaluación", "Visita domiciliaria", "Llamado de seguimiento", "Coordinación", "Otra"],
            )
            note = st.text_area(
                "Registro de la atención",
                placeholder="Anota motivo, acciones realizadas y respuesta de la persona. Registra solo información necesaria.",
                height=150,
            )
            agreements = st.text_area(
                "Acuerdos y plan de seguimiento",
                placeholder="Acuerdos, coordinaciones y próximos pasos.",
                height=100,
            )
            has_next_visit = st.checkbox("Programar próximo contacto")
            next_visit = (
                st.date_input("Fecha del próximo contacto", value=date.today())
                if has_next_visit else None
            )
            submitted = st.form_submit_button("Guardar atención", type="primary")

        if submitted:
            if not str(note or "").strip():
                st.error("Completa el registro de la atención antes de guardar.")
            else:
                payload = {
                    "record_id": selected_record,
                    "professional_id": user_id,
                    "fecha_atencion": visit_date.isoformat(),
                    "tipo_atencion": visit_type,
                    "registro": str(note).strip(),
                    "acuerdos": str(agreements or "").strip() or None,
                    "proxima_fecha": next_visit.isoformat() if next_visit else None,
                }
                try:
                    result = client.table("atenciones").insert(payload).select("id").execute()
                    if not result.data:
                        st.error("Supabase no confirmó el registro de la atención.")
                    else:
                        st.session_state["encounter_success"] = (
                            f'Atención guardada en el historial de {labels.get(selected_record, "la persona")}.'
                        )
                        st.rerun()
                except Exception:
                    st.error("No se pudo guardar la atención. Revisa la migración de atenciones y tus permisos.")

    success = st.session_state.pop("encounter_success", None)
    if success:
        st.success(success)

    st.markdown("### Historial de atenciones")
    selected_record_for_history = st.selectbox(
        "Ver historial de la persona",
        options=list(record_by_id),
        format_func=lambda value: labels.get(value, "Persona"),
        key="encounter_history_person",
    )
    try:
        entries = (
            client.table("atenciones")
            .select("id,record_id,professional_id,fecha_atencion,tipo_atencion,registro,acuerdos,proxima_fecha")
            .eq("record_id", selected_record_for_history)
            .order("fecha_atencion", desc=True)
            .execute()
            .data
            or []
        )
        profiles = (
            client.table("staff_profiles")
            .select("user_id,display_name")
            .execute()
            .data
            or []
        ) if is_admin else [profile]
        professional_names = {
            str(item.get("user_id")): item.get("display_name") or "Profesional"
            for item in profiles
        }
    except Exception:
        st.error("No se pudo cargar el historial. Verifica que se haya instalado la tabla segura de atenciones.")
        return

    st.markdown(f"**Paciente:** {labels.get(selected_record_for_history, 'Persona')}")
    if not entries:
        st.info("Esta persona todavía no tiene atenciones registradas.")
        return

    for entry in entries:
        recorded_by = professional_names.get(str(entry.get("professional_id")), "Profesional")
        visit_date_text = str(entry.get("fecha_atencion") or "Fecha no indicada")
        with st.expander(f'{visit_date_text} · {entry.get("tipo_atencion") or "Atención"} · {recorded_by}', expanded=True):
            st.write(entry.get("registro") or "Sin detalle registrado.")
            if entry.get("acuerdos"):
                st.markdown("**Acuerdos y plan**")
                st.write(entry["acuerdos"])
            if entry.get("proxima_fecha"):
                st.caption(f'Próximo contacto: {entry["proxima_fecha"]}')


def invoke_professional_admin_function(client, payload):
    """Llama a una Edge Function protegida; la clave administrativa queda en Supabase."""
    supabase_url = st.secrets.get("SUPABASE_URL", "").strip().rstrip("/")
    anon_key = st.secrets.get("SUPABASE_KEY", "").strip()
    if not supabase_url or not anon_key:
        raise ValueError("Falta la configuración pública de Supabase.")
    session = client.auth.get_session()
    access_token = session.get("access_token") if isinstance(session, dict) else getattr(session, "access_token", None)
    if not access_token:
        raise ValueError("La sesión venció. Cierra sesión y vuelve a ingresar.")
    request = urllib.request.Request(
        supabase_url + "/functions/v1/manage-professional",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"apikey": anon_key, "Authorization": "Bearer " + access_token, "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            result = json.loads(response.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as exc:
        try:
            result = json.loads(exc.read().decode("utf-8") or "{}")
            message = result.get("error") or result.get("message")
        except Exception:
            message = None
        raise RuntimeError(message or "Supabase no pudo completar la solicitud.") from None
    except (urllib.error.URLError, TimeoutError):
        raise RuntimeError("No se pudo conectar con la administración de Supabase.") from None
    if not isinstance(result, dict) or result.get("ok") is not True:
        raise RuntimeError((result.get("error") if isinstance(result, dict) else None) or "La solicitud no fue confirmada.")
    return result


def render_staff_access_manager(client):
    """Permite a administración invitar y habilitar profesionales."""
    st.markdown('<div class="section-label">Administración del equipo</div>', unsafe_allow_html=True)
    st.subheader("Usuarios y accesos")
    st.caption("Invita profesionales, habilita cuentas existentes y controla su acceso a la aplicación.")
    try:
        profiles = client.table("staff_profiles").select("user_id,display_name,role,active").order("display_name").execute().data or []
    except Exception:
        st.error("No se pudo cargar la lista del equipo.")
        return
    professionals = [row for row in profiles if row.get("role") == "professional"]
    if professionals:
        st.markdown("### Equipo profesional")
        st.dataframe(pd.DataFrame([{"Profesional": row.get("display_name") or "Sin nombre", "Acceso": "Activo" if row.get("active") else "Desactivado"} for row in professionals]), use_container_width=True, hide_index=True)
        for row in professionals:
            with st.container(border=True):
                col_name, col_status, col_action = st.columns([3, 1.2, 1.5])
                col_name.markdown("**" + (row.get("display_name") or "Profesional") + "**")
                col_status.caption("Acceso activo" if row.get("active") else "Acceso desactivado")
                action = "Desactivar acceso" if row.get("active") else "Habilitar acceso"
                if col_action.button(action, key="staff_toggle_" + str(row["user_id"])):
                    try:
                        client.table("staff_profiles").update({"active": not bool(row.get("active"))}).eq("user_id", row["user_id"]).eq("role", "professional").execute()
                        st.success("Acceso actualizado para " + (row.get("display_name") or "la persona profesional") + ".")
                        st.rerun()
                    except Exception:
                        st.error("No se pudo cambiar el acceso. Inténtalo de nuevo.")
    else:
        st.info("Todavía no hay profesionales registrados.")

    invite_tab, enable_tab = st.tabs(["Invitar profesional", "Habilitar cuenta existente"])
    options = ["Enfermería", "Medicina", "Terapia ocupacional", "Psicología", "Trabajo social", "Otra profesión"]
    with invite_tab:
        st.markdown("#### Crear acceso nuevo")
        st.caption("La persona recibirá un correo para aceptar la invitación y crear su contraseña.")
        with st.form("invite_professional_form"):
            new_name = st.text_input("Nombre y apellido", max_chars=120)
            new_email = st.text_input("Correo electrónico", max_chars=254)
            new_profession = st.selectbox("Profesión", options, key="invite_profession")
            new_other = st.text_input("Especifica si elegiste otra profesión", max_chars=80)
            send_invite = st.form_submit_button("Enviar invitación", type="primary")
        if send_invite:
            email = new_email.strip().lower()
            profession = new_other.strip() if new_profession == "Otra profesión" else new_profession
            if not new_name.strip() or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
                st.error("Escribe el nombre y un correo electrónico válido.")
            elif not profession:
                st.error("Indica la profesión para continuar.")
            else:
                try:
                    invoke_professional_admin_function(client, {"action": "invite", "email": email, "display_name": new_name.strip(), "profession": profession})
                    st.success("Invitación enviada a " + email + ". El perfil quedó habilitado.")
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))
    with enable_tab:
        st.markdown("#### Habilitar una cuenta ya invitada")
        st.caption("Úsalo si la cuenta ya existe en Supabase, pero aún no tiene perfil en la aplicación.")
        with st.form("enable_existing_professional_form"):
            existing_name = st.text_input("Nombre y apellido", max_chars=120, key="existing_professional_name")
            existing_email = st.text_input("Correo de la cuenta", max_chars=254, key="existing_professional_email")
            existing_profession = st.selectbox("Profesión", options, key="existing_profession")
            existing_other = st.text_input("Especifica si elegiste otra profesión", max_chars=80, key="existing_profession_other")
            enable_existing = st.form_submit_button("Habilitar profesional", type="primary")
        if enable_existing:
            email = existing_email.strip().lower()
            profession = existing_other.strip() if existing_profession == "Otra profesión" else existing_profession
            if not existing_name.strip() or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
                st.error("Escribe el nombre y el correo con que se creó la cuenta.")
            elif not profession:
                st.error("Indica la profesión para continuar.")
            else:
                try:
                    invoke_professional_admin_function(client, {"action": "enable_existing", "email": email, "display_name": existing_name.strip(), "profession": profession})
                    st.success(existing_name.strip() + " quedó habilitada como profesional.")
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))



def main():
    try:
        client = get_supabase_client()
    except Exception:
        st.error("No se pudo configurar la conexión con Supabase.")
        st.info("Revisa SUPABASE_URL y SUPABASE_KEY en .streamlit/secrets.toml.")
        return

    user_id = st.session_state.get("auth_user_id")
    if not user_id:
        render_password_recovery_bridge()
        # El código PKCE llega como parámetro de consulta. En ese caso se debe
        # mostrar únicamente el formulario de recuperación, sin la pantalla de acceso debajo.
        if st.query_params.get("code"):
            st.stop()
        render_login(client)
        return

    try:
        profiles = (
            client.table("staff_profiles")
            .select("user_id,display_name,role,active")
            .eq("user_id", user_id)
            .limit(1)
            .execute()
            .data
            or []
        )
    except Exception:
        st.error("No se pudo verificar tu acceso en Supabase.")
        return

    if (
        not profiles
        or not profiles[0].get("active")
        or profiles[0].get("role") not in {"admin", "professional"}
    ):
        try:
            client.auth.sign_out()
        except Exception:
            pass
        st.session_state.pop("auth_user_id", None)
        st.error("La cuenta no está habilitada. Contacta al administrador.")
        return

    profile = profiles[0]
    is_admin = profile["role"] == "admin"

    with st.sidebar:
        st.markdown(
            '<div class="care-brand"><div class="care-mark">+</div><div><b>Atención integral</b>'
            '<small>Personas mayores</small></div></div>',
            unsafe_allow_html=True,
        )
        st.caption(f'Sesión: {profile.get("display_name") or "Usuario"}')
        st.caption("ADMINISTRACIÓN" if is_admin else "PROFESIONAL DE ATENCIÓN")
        if st.button("Cerrar sesión"):
            try:
                client.auth.sign_out()
            finally:
                st.session_state.pop("auth_user_id", None)
                st.session_state.pop("supabase_client", None)
                st.rerun()
        st.markdown('<div class="nav-caption">MÓDULOS</div>', unsafe_allow_html=True)
        records_section = "Fichas y asignaciones" if is_admin else "Mis fichas"
        sections = [
            "Panel del equipo", records_section, "Nueva evaluación",
            "Atenciones", "Seguimiento", "Informes PDF",
        ]
        if is_admin:
            sections.extend(["Asignar fichas", "Equipo y accesos"])
        section = st.radio("Sección", sections, label_visibility="collapsed", key="hospital_navigation")

    if section == "Equipo y accesos" and is_admin:
        render_staff_access_manager(client)
        return
    if section == "Nueva evaluación":
        render_entry_form(client, user_id, is_admin)
        return
    if section == "Asignar fichas" and is_admin:
        render_assignment_manager(client)
        return

    st_autorefresh(interval=10_000, key="dashboard_refresh")
    try:
        records = load_records(client)
    except Exception:
        st.error("No se pudieron leer las fichas permitidas para esta cuenta.")
        st.info("Verifica que tu perfil esté activo y que las fichas estén asignadas.")
        return

    df = pd.DataFrame(records)
    if "es_demo" in df.columns and df["es_demo"].fillna(False).astype(bool).any():
        st.info("Datos ficticios de demostración: úsalos para probar el flujo, no para atención clínica real.")
    if df.empty:
        if section in {records_section, "Informes PDF"}:
            st.info("Todavía no hay fichas disponibles para esta cuenta.")
            return
        st.info("Aún no hay fichas. Usa **Nueva evaluación** para registrar la primera.")
        return

    if section == records_section:
        render_my_records(client, records, profile, is_admin)
        return
    if section == "Atenciones":
        render_encounter_log(client, records, user_id, profile, is_admin)
        return
    if section == "Informes PDF":
        render_record_pdf_library(records)
        return

    for column in ["edad", "caidas_ultimo_ano", "hospitalizaciones_ultimo_ano"]:
        if column in df.columns:
            df[column] = pd.to_numeric(df[column], errors="coerce")

    # Segmentadores horizontales, visibles como filtros de informe.
    st.markdown(
        '<div class="hospital-hero"><div class="eyebrow">Centro de información · Personas mayores</div>'
        '<h1>Panel de atención integral</h1>'
        '<p>Una mirada clara al seguimiento, las evaluaciones y el trabajo del equipo.</p>'
        '<span class="badge">● Datos actualizados automáticamente cada 10 segundos</span></div>',
        unsafe_allow_html=True,
    )

    st.markdown('<div class="section-label">Segmentadores</div>', unsafe_allow_html=True)
    filter_cols = st.columns(4)
    options = {
        "comuna": sorted(df["comuna"].dropna().astype(str).unique()) if "comuna" in df else [],
        "sexo": sorted(df["sexo"].dropna().astype(str).unique()) if "sexo" in df else [],
        "derivacion": sorted(df["derivacion"].dropna().astype(str).unique()) if "derivacion" in df else [],
        "vive_solo": sorted(df["vive_solo"].dropna().astype(str).unique()) if "vive_solo" in df else [],
    }
    comuna_sel = filter_cols[0].multiselect("Comuna", options["comuna"], key="pb_comuna")
    sexo_sel = filter_cols[1].multiselect("Sexo", options["sexo"], key="pb_sexo")
    derivacion_sel = filter_cols[2].multiselect("Derivación", options["derivacion"], key="pb_derivacion")
    vive_sel = filter_cols[3].multiselect("¿Vive solo/a?", options["vive_solo"], key="pb_vive_solo")

    filtered = df.copy()
    for column, selected in [
        ("comuna", comuna_sel), ("sexo", sexo_sel),
        ("derivacion", derivacion_sel), ("vive_solo", vive_sel),
    ]:
        if selected and column in filtered.columns:
            filtered = filtered[filtered[column].astype(str).isin(selected)]

    if filtered.empty:
        st.warning("Los segmentadores seleccionados no tienen fichas. Limpia uno o más filtros.")
        return

    if section == "Seguimiento":
        render_followup_assistant(filtered)
        return

    data = make_risk_flags(filtered)
    n = len(data)
    review = data[data["factores_riesgo"] >= 3].copy()
    required_fields = ["nombres", "apellido_paterno", "comuna", "telefono", "fecha_evaluacion", "profesional_evaluador"]
    missing_fields = pd.Series(False, index=data.index, dtype=bool)
    for field in required_fields:
        if field not in data.columns:
            missing_fields |= True
        else:
            missing_fields |= data[field].fillna("").astype(str).str.strip().eq("")
    incomplete_count = int(missing_fields.sum())

    def missing_referral(value):
        if pd.isna(value):
            return True
        text = str(value).strip()
        return not text or has_any(text, ["sin deriv", "ninguna", "no aplica", "no"])

    referral_values = data.get("derivacion", pd.Series(None, index=data.index))
    no_referral_count = int(referral_values.apply(missing_referral).sum())
    with_referral = n - no_referral_count

    def kpi_card(label, value, note, accent):
        st.markdown(
            f'<div class="kpi-card" style="--accent:{accent}">'
            f'<div class="kpi-label">{label}</div>'
            f'<div class="kpi-value">{value}</div>'
            f'<div class="kpi-note">{note}</div></div>',
            unsafe_allow_html=True,
        )

    kpi_cols = st.columns(4)
    age_mean = pd.to_numeric(data.get("edad", pd.Series(dtype="float64")), errors="coerce").mean()
    with kpi_cols[0]: kpi_card("Personas registradas", f"{n:,}", "Fichas visibles según tus permisos", "#174b59")
    with kpi_cols[1]: kpi_card("Edad promedio", f"{age_mean:.1f}" if pd.notna(age_mean) else "—", "Años · registros con edad informada", "#6f9987")
    with kpi_cols[2]: kpi_card("Para revisión del equipo", f"{len(review):,}", "Criterio descriptivo configurado", "#b46f54")
    with kpi_cols[3]: kpi_card("Con derivación registrada", f"{with_referral:,}", f"{(with_referral / n * 100) if n else 0:.0f}% de las fichas visibles", "#c5a66a")

    st.markdown(
        f'<div class="insight-card"><b>Lectura ejecutiva:</b> hay {n:,} fichas en esta vista; '
        f'{with_referral:,} registran una derivación, {len(review):,} cumplen el criterio descriptivo de revisión '
        f'y {incomplete_count:,} presentan campos pendientes. Los conteos cambian al ajustar los segmentadores.</div>',
        unsafe_allow_html=True,
    )

    st.markdown('<div class="section-label">Indicadores de seguimiento</div>', unsafe_allow_html=True)
    risk_metrics = [
        ("Vive solo/a", pct(data["riesgo_vive_solo"]), "#527b83"),
        ("Polifarmacia", pct(data["riesgo_polifarmacia"]), "#6f9987"),
        ("Caídas último año", pct(data["riesgo_caidas"]), "#b46f54"),
        ("Dependencia Barthel", pct(data["riesgo_barthel"]), "#c5a66a"),
        ("MMSE alterado*", pct(data["riesgo_mmse"]), "#174b59"),
        ("Pfeiffer alterado*", pct(data["riesgo_pfeiffer"]), "#7c9b9a"),
        ("Yesavage positivo*", pct(data["riesgo_yesavage"]), "#a97d70"),
        ("Riesgo social*", pct(data["riesgo_social"]), "#4f806e"),
    ]
    for start in range(0, len(risk_metrics), 4):
        row = st.columns(4)
        for col, (label, value, accent) in zip(row, risk_metrics[start:start + 4]):
            with col:
                st.markdown(
                    f'<div class="risk-mini" style="--accent:{accent}"><span>{label}</span>'
                    f'<b>{value:.1f}%</b><div class="risk-track"><i style="width:{min(max(value, 0), 100):.1f}%;background:{accent}"></i></div></div>',
                    unsafe_allow_html=True,
                )
    st.caption(f"Factores configurados promedio: {data['factores_riesgo'].mean():.1f} por ficha · *Indicadores descriptivos registrados; no constituyen diagnóstico clínico.")

    st.markdown('<div class="section-label">Lectura del equipo</div>', unsafe_allow_html=True)
    tab_cover, tab_assessments, tab_followup = st.tabs([
        "Cobertura y perfil", "Evaluaciones", "Derivaciones y revisión",
    ])

    with tab_cover:
        cover_left, cover_right = st.columns(2)
        with cover_left:
            if "comuna" in data:
                commune_counts = data["comuna"].fillna("Sin comuna").replace("", "Sin comuna").astype(str).value_counts().head(10).sort_values().rename_axis("Comuna").reset_index(name="Fichas")
                fig = px.bar(commune_counts, x="Fichas", y="Comuna", orientation="h", text="Fichas", color_discrete_sequence=["#6f9987"])
                fig.update_traces(textposition="outside", marker_line_width=0)
                fig.update_layout(title=dict(text="Fichas por comuna", font=dict(size=15, color="#193b48")), showlegend=False, xaxis_title=None, yaxis_title=None, paper_bgcolor="white", plot_bgcolor="white", font=dict(family="Arial, sans-serif", color="#617579", size=11), margin=dict(l=10, r=26, t=48, b=15), height=330, xaxis=dict(showgrid=True, gridcolor="#edf0e9", zeroline=False), yaxis=dict(showgrid=False))
                st.plotly_chart(fig, use_container_width=True)
        with cover_right:
            if "edad" in data:
                ages = pd.to_numeric(data["edad"], errors="coerce")
                bins = [0, 59, 69, 79, 89, 120]
                age_labels = ["Menos de 60", "60–69", "70–79", "80–89", "90 y más"]
                age_groups = pd.cut(ages, bins=bins, labels=age_labels, include_lowest=True).value_counts().reindex(age_labels, fill_value=0).rename_axis("Grupo de edad").reset_index(name="Personas")
                fig = px.bar(age_groups, x="Grupo de edad", y="Personas", text="Personas", color_discrete_sequence=["#c5a66a"])
                fig.update_traces(textposition="outside", marker_line_width=0)
                fig.update_layout(title=dict(text="Personas por grupo de edad", font=dict(size=15, color="#193b48")), showlegend=False, xaxis_title=None, yaxis_title=None, paper_bgcolor="white", plot_bgcolor="white", font=dict(family="Arial, sans-serif", color="#617579", size=11), margin=dict(l=10, r=18, t=48, b=15), height=330, xaxis=dict(showgrid=False), yaxis=dict(showgrid=True, gridcolor="#edf0e9", zeroline=False))
                st.plotly_chart(fig, use_container_width=True)
        st.caption("Las visualizaciones se actualizan con los segmentadores superiores y muestran únicamente las fichas permitidas para esta cuenta.")

    with tab_assessments:
        st.caption("Distribuciones registradas para apoyar la revisión profesional; no son diagnósticos automáticos.")
        assessment_rows = [
            ("barthel_grado", "Barthel · funcionalidad"),
            ("mmse_interpretacion", "MMSE · interpretación registrada"),
            ("pfeiffer_interpretacion", "Pfeiffer · interpretación registrada"),
            ("yesavage_interpretacion", "Yesavage · resultado registrado"),
            ("clasificacion_social", "Clasificación social"),
        ]
        for row_start in range(0, len(assessment_rows), 2):
            chart_cols = st.columns(2)
            for col, (field, title) in zip(chart_cols, assessment_rows[row_start:row_start + 2]):
                with col:
                    chart_counts(data, field, title)

    with tab_followup:
        follow_left, follow_right = st.columns([1, 1.45])
        with follow_left:
            referral_values = data.get("derivacion", pd.Series("Sin información", index=data.index)).fillna("Sin información").replace("", "Sin información").astype(str)
            referral_counts = referral_values.value_counts().rename_axis("Estado").reset_index(name="Fichas")
            if not referral_counts.empty:
                fig = px.pie(referral_counts, names="Estado", values="Fichas", hole=.7, color_discrete_sequence=["#174b59", "#6f9987", "#c5a66a", "#b46f54", "#b8c7bf"])
                fig.update_traces(textposition="inside", textinfo="percent", marker=dict(line=dict(color="white", width=3)))
                fig.update_layout(title=dict(text="Estado de las derivaciones", font=dict(size=15, color="#193b48")), paper_bgcolor="white", font=dict(family="Arial, sans-serif", color="#617579", size=11), margin=dict(l=10, r=10, t=48, b=10), height=330, legend=dict(orientation="h", y=-.12, x=0))
                st.plotly_chart(fig, use_container_width=True)
            st.metric("Fichas con campos pendientes", incomplete_count)
            st.metric("Sin derivación registrada", no_referral_count)
        with follow_right:
            st.markdown("### Revisión del equipo")
            st.caption("Criterio descriptivo configurado · no determina prioridad clínica")
            if review.empty:
                st.success("No hay fichas que cumplan este criterio con los filtros actuales.")
            else:
                display_columns = [c for c in ["nombres", "apellido_paterno", "comuna", "fecha_evaluacion", "derivacion", "factores_riesgo"] if c in review.columns]
                alerts = review[display_columns].sort_values("factores_riesgo", ascending=False).rename(columns={"nombres":"Nombres", "apellido_paterno":"Apellido paterno", "comuna":"Comuna", "fecha_evaluacion":"Fecha de evaluación", "derivacion":"Derivación", "factores_riesgo":"Indicadores configurados"})
                st.dataframe(alerts, use_container_width=True, hide_index=True, height=350)
            st.caption("Las evaluaciones deben ser interpretadas por profesionales; este panel solo organiza la información registrada.")


if __name__ == "__main__":
    main()
