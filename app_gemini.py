import streamlit as st
from google import genai
import json
import re
import io

from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import ParagraphStyle

# 日本語PDF用フォント登録（reportlab組み込みのCIDフォント。追加ファイル不要）
pdfmetrics.registerFont(UnicodeCIDFont('HeiseiKakuGo-W5'))

# ============================================================
# 画面設定・韓国風デザイン（パステル×丸み）
# ============================================================
st.set_page_config(page_title="AI旅行プランナー", page_icon="⭐️", layout="wide")

st.html("""
<style>
@import url('https://fonts.googleapis.com/css2?family=M+PLUS+Rounded+1c:wght@400;700;800&family=Noto+Sans+JP:wght@400;500&display=swap');
:root{
  --pink:#FFD6E0; --lavender:#E5DBFF; --mint:#CFF5E7;
  --cream:#FFF8F3; --coral:#FF8FA3; --plum:#4A3B52;
}
html, body, [class*="css"] { font-family:'Noto Sans JP', sans-serif; }
.stApp{ background: linear-gradient(160deg, var(--cream) 0%, var(--pink) 45%, var(--lavender) 100%); }
h1,h2,h3{ font-family:'M PLUS Rounded 1c', sans-serif !important; color:var(--plum); }

.hero{
  background: linear-gradient(120deg, var(--pink), var(--lavender));
  border-radius:24px; padding:28px 32px; margin-bottom:20px;
  box-shadow:0 8px 24px rgba(74,59,82,0.12);
}
.hero h1{ margin:0; font-size:30px; }
.hero p{ margin:6px 0 0; color:var(--plum); opacity:.85; }

.chip{
  display:inline-block; background:#fff; border:1.5px solid var(--coral);
  color:var(--coral); border-radius:999px; padding:4px 14px; font-size:12.5px;
  font-weight:700; margin:2px 6px 2px 0;
}

.summary-banner{
  background:#fff; border-left:6px solid var(--coral); border-radius:14px;
  padding:14px 18px; margin-bottom:20px; color:var(--plum); font-size:14px;
  box-shadow:0 4px 12px rgba(74,59,82,0.08);
}

.day-card{
  background:#fff; border-radius:20px; margin-bottom:24px; overflow:hidden;
  box-shadow:0 6px 18px rgba(74,59,82,0.10);
}
.day-head{
  background:linear-gradient(120deg, var(--coral), var(--lavender));
  color:#fff; padding:14px 22px; font-family:'M PLUS Rounded 1c', sans-serif;
  font-weight:800; font-size:18px; display:flex; justify-content:space-between; align-items:center;
}
.day-theme{ font-size:12.5px; font-weight:400; opacity:.9; }

.event-row{
  display:grid; grid-template-columns:88px 70px 1fr; gap:14px;
  padding:14px 22px; border-bottom:1px dashed #F1E3EA; align-items:start;
}
.event-row:last-child{ border-bottom:none; }
.event-time{ font-weight:800; color:var(--coral); font-size:14px; }
.event-travel{ font-size:12px; color:#9C8AA5; }
.event-place{ font-weight:700; color:var(--plum); }
.event-activity{ font-size:13.5px; color:#5C4F63; margin-top:2px; }
.event-note{ font-size:12px; color:#9C8AA5; margin-top:2px; }

.tag-mini{ display:inline-block; font-size:10.5px; font-weight:700; padding:1px 8px; border-radius:999px; margin-left:6px; }
.tag-グルメ{ background:#FFE8D6; color:#C5691B; }
.tag-絶景{ background:#DCEFFB; color:#1E77B4; }
.tag-歴史文化{ background:#EFE3F7; color:#7A44A8; }
.tag-フォトジェニック{ background:#FFDCE8; color:#D63A6A; }
</style>
""")

st.html("""
<div class="hero">
  <h1>⭐️ AI旅行プランナー</h1>
  <p>飛行機やホテル、好みのジャンルに合わせて、あなただけの旅のしおりを作成</p>
</div>
""")

# ============================================================
# サイドバー：APIキー
# ============================================================
st.sidebar.header("🔑 AIの設定")
st.sidebar.write("Google AI StudioのAPIキーを入力してください。")
api_key = st.sidebar.text_input("APIキー", type="password", placeholder="AIza...")

# ============================================================
# 入力フォーム
# ============================================================
st.subheader("🎒 旅行の基本条件")
c1, c2, c3 = st.columns(3)
with c1:
    destination = st.text_input("行き先は？", placeholder="例：京都、箱根、北海道など")
with c2:
    days = st.slider("旅行の日数は？", min_value=1, max_value=7, value=2)
with c3:
    budget = st.selectbox(
        "予算のイメージ（1人あたり・交通宿泊費込みなど）は？",
        ["30,000円以下", "30,000〜60,000円", "60,000〜100,000円", "100,000円以上"]
    )

st.subheader("👥 同行者・目的")
companion = st.radio(
    "誰と行きますか？",
    ["一人旅", "カップル・夫婦", "家族旅行", "友人グループ"],
    horizontal=True,
)

st.subheader("✨ こだわりジャンル（複数選択OK）")
genres = st.multiselect(
    "重視したいポイントを選んでください（未選択ならAIがバランスよく提案します）",
    ["グルメ重視", "自然・絶景重視", "アクティビティ重視", "歴史文化重視", "フォトジェニック重視"],
)

chips_html = f'<span class="chip">👥 {companion}</span>' + "".join(f'<span class="chip">✨ {g}</span>' for g in genres)
st.html(chips_html)

st.subheader("🕒 詳細設定（任意・決まっていれば入力）")
st.caption("※決まっていない項目は空欄のままで構いません。AIが最適なプランを自動判断します。")
col1, col2 = st.columns(2)
with col1:
    flight_arrival = st.text_input("往路（到着便）の時刻", placeholder="例：1日目 10:30 那覇空港着")
with col2:
    flight_departure = st.text_input("復路（帰りの便）の時刻", placeholder="例：最終日 18:00 那覇空港発")
hotel_location = st.text_input("宿泊場所（ホテル名やエリア）", placeholder="例：河口湖周辺、博多駅近く、ホテル○○など")

st.subheader("💡 やりたいこと・リクエスト")
memo = st.text_area("自由に書いてください", placeholder="例：温泉に入ってゆっくりしたい、美味しい海鮮を食べたい、綺麗な景色を見たい")


# ============================================================
# プロンプト作成・AI呼び出し
# ============================================================
def build_prompt(destination, days, budget, companion, genres, flight_arrival, flight_departure, hotel_location, memo):
    arr_text = flight_arrival if flight_arrival else "指定なし（一般的な時間帯で開始してください）"
    dep_text = flight_departure if flight_departure else "指定なし（一般的な時間帯で終了してください）"
    hotel_text = hotel_location if hotel_location else "指定なし（行程に合わせて移動に便利な宿泊エリアを提案してください）"
    genre_text = "、".join(genres) if genres else "指定なし（バランスよく提案してください）"
    memo_text = memo if memo else "特になし"

    return f"""あなたは優秀なツアープランナーです。以下の条件で、日本語で旅行プランを作成してください。

【旅行の条件】
- 行き先: {destination}
- 日数: {days}日間
- 予算: {budget}
- 同行者・目的: {companion}
- こだわりジャンル: {genre_text}
- 到着便の時刻: {arr_text}
- 帰りの便の時刻: {dep_text}
- 宿泊場所: {hotel_text}
- 要望: {memo_text}

【出力ルール】
- まず、この旅全体の雰囲気を一言で表す summary（60字以内。同行者・こだわりジャンルを反映すること）を作ること
- 到着・出発便の時刻指定がある場合は、それに合わせた現実的なスケジュールにすること
- 宿泊場所の指定がある場合は、そこを拠点とした効率的なルートにすること
- こだわりジャンルが指定されている場合は、それに沿ったスポットを優先的に組み込み、該当するイベントの tag に反映すること（"グルメ"／"絶景"／"歴史文化"／"フォトジェニック"のいずれか。当てはまらなければ空文字）
- travel_minutes（ひとつ前の場所からの移動時間の目安・分）は現実的な値を推定すること
- 出力は次のJSON形式のみとし、説明文やMarkdownのコードフェンス（```）は一切付けないこと

{{
  "summary": "string",
  "days": [
    {{
      "day": 1,
      "theme": "string（この日のテーマを一言で）",
      "events": [
        {{
          "time": "HH:MM",
          "travel_minutes": 0,
          "place": "string",
          "activity": "string（何をするか）",
          "note": "string（補足。無ければ空文字）",
          "tag": "string（グルメ／絶景／歴史文化／フォトジェニック／空文字のいずれか）"
        }}
      ]
    }}
  ]
}}"""


def call_gemini(api_key, prompt):
    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model="gemini-3.5-flash",
        contents=prompt
    )
    return response.text


def extract_json(text):
    cleaned = text.strip()
    cleaned = re.sub(r"^```json", "", cleaned, flags=re.IGNORECASE).strip()
    cleaned = re.sub(r"^```", "", cleaned).strip()
    cleaned = re.sub(r"```$", "", cleaned).strip()
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("JSONが見つかりませんでした。")
    return json.loads(cleaned[start:end + 1])


# ============================================================
# カード表示
# ============================================================
def render_itinerary(plan):
    if plan.get("summary"):
        st.html(f'<div class="summary-banner">💌 {plan["summary"]}</div>')

    for day in plan.get("days", []):
        rows_html = ""
        for e in day.get("events", []):
            tag = e.get("tag") or ""
            tag_html = f'<span class="tag-mini tag-{tag}">{tag}</span>' if tag else ""
            travel = e.get("travel_minutes")
            travel_str = f"移動{travel}分" if travel else ""
            rows_html += (
                '<div class="event-row">'
                f'<div class="event-time">{e.get("time", "-")}</div>'
                f'<div class="event-travel">{travel_str}</div>'
                '<div>'
                f'<div class="event-place">{e.get("place", "-")}{tag_html}</div>'
                f'<div class="event-activity">{e.get("activity", "")}</div>'
                f'<div class="event-note">{e.get("note", "")}</div>'
                '</div>'
                '</div>'
            )
        card_html = (
            '<div class="day-card">'
            '<div class="day-head">'
            f'<span>{day.get("day")}日目</span>'
            f'<span class="day-theme">{day.get("theme", "")}</span>'
            '</div>'
            f'{rows_html}'
            '</div>'
        )
        st.html(card_html)


# ============================================================
# PDF生成
# ============================================================
def build_pdf(plan, destination):
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, topMargin=20 * mm, bottomMargin=20 * mm)

    title_style = ParagraphStyle('title', fontName='HeiseiKakuGo-W5', fontSize=18, leading=22,
                                  textColor=colors.HexColor('#4A3B52'), spaceAfter=10)
    summary_style = ParagraphStyle('summary', fontName='HeiseiKakuGo-W5', fontSize=10, leading=14,
                                    textColor=colors.HexColor('#9C8AA5'), spaceAfter=14)
    day_style = ParagraphStyle('day', fontName='HeiseiKakuGo-W5', fontSize=13, leading=18,
                                textColor=colors.white, backColor=colors.HexColor('#FF8FA3'),
                                spaceBefore=14, spaceAfter=6, leftIndent=6)
    cell_style = ParagraphStyle('cell', fontName='HeiseiKakuGo-W5', fontSize=9, leading=13)

    story = [Paragraph(f"{destination or '旅の'}しおり", title_style)]
    if plan.get("summary"):
        story.append(Paragraph(plan["summary"], summary_style))

    for day in plan.get("days", []):
        story.append(Paragraph(f'{day.get("day")}日目　{day.get("theme","")}', day_style))
        data = [["時刻", "移動", "場所", "内容", "備考"]]
        for e in day.get("events", []):
            travel = e.get("travel_minutes")
            data.append([
                e.get("time", "-"),
                f"{travel}分" if travel not in (None, "") else "-",
                e.get("place", "-"),
                e.get("activity", ""),
                e.get("note", ""),
            ])
        wrapped = [[Paragraph(str(c), cell_style) for c in row] for row in data]
        table = Table(wrapped, colWidths=[16 * mm, 14 * mm, 32 * mm, 55 * mm, 35 * mm])
        table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#FFE3EC')),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#EEDCE4')),
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ]))
        story.append(table)
        story.append(Spacer(1, 10))

    doc.build(story)
    buffer.seek(0)
    return buffer


# ============================================================
# 実行
# ============================================================
if st.button("✨ この条件でプランを作成する！", type="primary", use_container_width=True):
    if not api_key:
        st.warning("⚠️ 左側のサイドバーにGoogleのAPIキーを入力してください！")
    elif not destination:
        st.warning("⚠️ 行き先を入力してください！")
    else:
        with st.spinner("🤖 最新AIが飛行機の時間や宿泊地を考慮してプランを考えています..."):
            try:
                prompt = build_prompt(destination, days, budget, companion, genres,
                                       flight_arrival, flight_departure, hotel_location, memo)
                text = call_gemini(api_key, prompt)
                try:
                    plan = extract_json(text)
                    st.session_state["plan"] = plan
                    st.session_state["destination"] = destination
                except Exception as parse_err:
                    st.error(f"プランの解析に失敗しました：{parse_err}")
                    with st.expander("AIの生の応答を見る"):
                        st.code(text)
            except Exception as e:
                st.error(f"エラーが発生しました: {e}\n（※APIキーが合っているか確認してください）")

if "plan" in st.session_state:
    st.success("🎉 プランが完成しました！")
    render_itinerary(st.session_state["plan"])

    pdf_buffer = build_pdf(st.session_state["plan"], st.session_state.get("destination", ""))
    st.download_button(
        "📄 このしおりをPDFで保存",
        data=pdf_buffer,
        file_name=f'{st.session_state.get("destination", "travel")}_旅のしおり.pdf',
        mime="application/pdf",
        use_container_width=True,
    )