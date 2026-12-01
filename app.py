"""
구독 다이어트 에이전트 (Subscription Diet Agent)
- 표에 구독 정보를 입력하면 에이전트가
  ① 파악 → ② 분석 → ③ 판단 → ④ 실행(해지 안내 + 결제일 리마인드) 순서로 처리합니다.
- 외부 API 없이 Python + Streamlit만으로 동작합니다. (PC·모바일 겸용)

실행 방법:  streamlit run app.py
"""

import calendar
import re
import time
from dataclasses import dataclass, field
from datetime import date, timedelta
from urllib.parse import quote

# ─────────────────────────────────────────────
# 1. 서비스 정보
#    link: 공식 해지 안내 페이지 / how: 앱 안에서 해지하는 경로
#    (2026-12-01 검색으로 확인한 정보만 넣었고, 나머지는 검색 링크로 대신합니다.
#     서비스 화면은 업데이트로 바뀔 수 있습니다.)
# ─────────────────────────────────────────────
CATEGORIES = {
    "🎬 OTT": ["넷플릭스", "티빙", "웨이브", "쿠팡플레이", "디즈니+", "왓챠"],
    "🤖 AI·LLM": ["ChatGPT", "Claude", "Gemini", "Perplexity", "Midjourney"],
    "🛵 배달": ["배민클럽", "요기패스X"],
    "🛍️ 멤버십": ["네이버플러스 멤버십", "쿠팡 와우", "컬리멤버스"],
    "🎵 음악": ["유튜브 프리미엄", "멜론", "지니", "스포티파이", "바이브"],
    "☁️ 클라우드·기타": ["iCloud+", "Google One", "밀리의서재"],
}
CUSTOM_CATEGORY = "➕ 직접 추가"
NO_OVERLAP_CATEGORIES = {"☁️ 클라우드·기타", CUSTOM_CATEGORY}

# price: 요금제·가격을 확인하는 공식 페이지
# cancel: [해지하기] 버튼이 연결되는 곳 / direct=True 이면 로그인 후 바로 해지·구독관리 화면
# how: 해지 경로 (공식 화면 기준, 2026-12-01 확인)
SERVICE_INFO = {
    # OTT
    "넷플릭스": {"price": "https://help.netflix.com/ko/node/24926", "cancel": "https://www.netflix.com/cancelplan", "direct": True,
              "how": "멤버십 관리 → 해지 → 해지 완료"},
    "티빙": {"price": "https://www.tving.com", "cancel": "https://www.tving.com", "direct": False,
           "how": "프로필 → 고객센터 → 다음 회차 결제 해지"},
    "웨이브": {"price": "https://www.wavve.com", "cancel": "https://www.wavve.com", "direct": False,
            "how": "MY → 이용권 → 이용권 내역에서 해지"},
    "쿠팡플레이": {"price": "https://www.coupang.com", "cancel": "https://www.coupang.com", "direct": False,
              "how": "와우 멤버십 혜택이라 와우를 해지해야 해요: 마이쿠팡 → 설정 → 와우 멤버십 → 해지하기"},
    "디즈니+": {"price": "https://www.disneyplus.com/ko-kr", "cancel": "https://www.disneyplus.com/ko-kr", "direct": False, "how": ""},
    "왓챠": {"price": "https://watcha.com", "cancel": "https://watcha.com", "direct": False,
           "how": "프로필 → 설정 → 하단 '해지 신청' (앱: 마이페이지 → 설정 → 계정 설정 → 해지하기)"},
    # AI·LLM
    "ChatGPT": {"price": "https://chatgpt.com/ko-KR/pricing/", "cancel": "https://help.openai.com/ko-kr/articles/7232927", "direct": False,
                "how": "가입한 곳(웹·앱스토어·구글플레이)에서 취소"},
    "Claude": {"price": "https://claude.com/ko/pricing", "cancel": "https://claude.ai/settings/billing", "direct": True,
               "how": "설정 → 청구 → 취소"},
    "Gemini": {"price": "https://one.google.com/about/plans?hl=ko", "cancel": "https://support.google.com/googleone/?hl=ko", "direct": False,
               "how": "Google One 멤버십 취소하기 안내 참고"},
    "Perplexity": {"price": "https://www.perplexity.ai", "cancel": "https://www.perplexity.ai", "direct": False,
                   "how": "계정의 구독·청구 설정에서 자동 갱신 해제"},
    "Midjourney": {"price": "https://docs.midjourney.com/hc/en-us/articles/27870484040333-Comparing-Midjourney-Plans",
                   "cancel": "https://www.midjourney.com/account/", "direct": True, "how": "Manage Subscription → Cancel Plan"},
    # 배달
    "배민클럽": {"price": "https://www.baemin.com", "cancel": "https://www.baemin.com", "direct": False,
             "how": "앱: 마이배민 → 배민클럽 → 해지하기 → 배민클럽 해지하기"},
    "요기패스X": {"price": "https://www.yogiyo.co.kr", "cancel": "https://www.yogiyo.co.kr", "direct": False,
              "how": "앱: 마이요기요 → 요기패스X 관리에서 해지"},
    # 멤버십
    "네이버플러스 멤버십": {"price": "https://www.naver.com", "cancel": "https://www.naver.com", "direct": False,
                   "how": "MY 멤버십 → 설정 → 네이버플러스 멤버십 관리 → 멤버십 해지하기"},
    "쿠팡 와우": {"price": "https://www.coupang.com", "cancel": "https://www.coupang.com", "direct": False,
              "how": "마이쿠팡 → 설정 → 와우 멤버십 → 해지하기 → 해지 신청 완료하기"},
    "컬리멤버스": {"price": "https://www.kurly.com", "cancel": "https://www.kurly.com", "direct": False, "how": ""},
    # 음악
    "유튜브 프리미엄": {"price": "https://www.youtube.com/premium", "cancel": "https://www.youtube.com/paid_memberships", "direct": True,
                 "how": "유료 멤버십 → 멤버십 관리 → 해지"},
    "멜론": {"price": "https://www.melon.com", "cancel": "https://www.melon.com", "direct": False,
           "how": "내정보 → 이용권/쿠폰/캐시 → 변경/해지"},
    "지니": {"price": "https://www.genie.co.kr", "cancel": "https://www.genie.co.kr", "direct": False, "how": ""},
    "스포티파이": {"price": "https://www.spotify.com/kr-ko/premium/", "cancel": "https://support.spotify.com/kr-ko/", "direct": False,
              "how": "계정 페이지 → 구독 관리 → Premium 해지"},
    "바이브": {"price": "https://vibe.naver.com", "cancel": "https://vibe.naver.com", "direct": False, "how": ""},
    # 클라우드·기타
    "iCloud+": {"price": "https://www.apple.com/kr/icloud/", "cancel": "https://support.apple.com/ko-kr/118428", "direct": False,
                "how": "아이폰 설정 → 사용자 이름 → 구독"},
    "Google One": {"price": "https://one.google.com/about/plans?hl=ko", "cancel": "https://support.google.com/googleone/?hl=ko", "direct": False,
                   "how": "Google One 멤버십 취소하기 안내 참고"},
    "밀리의서재": {"price": "https://www.millie.co.kr", "cancel": "https://www.millie.co.kr", "direct": False,
              "how": "관리 → 나의 정기구독 → 나의 정기구독 관리 → 자동 결제 해지 신청"},
}
APP_STORE_TIP = "앱스토어·구글플레이로 결제했다면 그 스토어의 '구독' 메뉴에서 해지해야 해요."


def search_link(name, what="구독 해지 방법"):
    return "https://www.google.com/search?q=" + quote(f"{name} {what}")


def default_link(name):
    """[해지하기] 버튼 링크"""
    return SERVICE_INFO.get(name, {}).get("cancel") or search_link(name)


def price_link(name):
    """가격 확인 링크"""
    return SERVICE_INFO.get(name, {}).get("price") or search_link(name, "요금제 가격")


def cancel_label(name, link):
    """버튼 문구: 해지 화면 바로가기 / 홈페이지 / 검색"""
    if "google.com/search" in link:
        return "해지 방법 찾기", "search"
    info = SERVICE_INFO.get(name, {})
    if link == info.get("cancel") and not info.get("direct"):
        return "홈페이지에서 해지", "home"
    return "해지하기", "direct"


# 한 달 사용 빈도 → 월 사용 횟수(어림값)
FREQ = {"거의 안 씀": 0, "월 1~2회": 2, "주 1회": 4, "주 2~3회": 10, "거의 매일": 25}
FREQ_LABELS = list(FREQ)

# 시연용 예시 데이터 (금액은 모두 가상의 예시 금액입니다)
SAMPLE_DATA = [
    ("넷플릭스", "🎬 OTT", 13000, "주 2~3회", 15),
    ("티빙", "🎬 OTT", 10000, "월 1~2회", 3),
    ("쿠팡플레이", "🎬 OTT", 0, "월 1~2회", 20),
    ("ChatGPT", "🤖 AI·LLM", 29000, "거의 매일", 10),
    ("Claude", "🤖 AI·LLM", 29000, "거의 매일", 5),
    ("Gemini", "🤖 AI·LLM", 29000, "월 1~2회", 22),
    ("배민클럽", "🛵 배달", 3000, "주 1회", 8),
    ("요기패스X", "🛵 배달", 5000, "월 1~2회", 18),
    ("쿠팡 와우", "🛍️ 멤버십", 8000, "주 2~3회", 1),
    ("유튜브 프리미엄", "🎵 음악", 15000, "거의 매일", 12),
    ("밀리의서재", "☁️ 클라우드·기타", 10000, "거의 안 씀", 25),
]

KEEP, DOWNGRADE, CANCEL, CHECK = "🟢 유지", "🟡 다운그레이드", "🔴 해지", "⚪ 확인 필요"


# ─────────────────────────────────────────────
# 2. 에이전트 (UI와 분리된 순수 로직)
# ─────────────────────────────────────────────
@dataclass
class Subscription:
    name: str
    category: str
    price: int        # 월 요금(원)
    freq: str         # 한 달 사용 빈도
    pay_day: int      # 매월 결제일(1~31)
    link: str = ""    # 해지 안내 링크

    @property
    def uses(self):
        return FREQ.get(self.freq, 0)

    @property
    def cost_per_use(self):
        return None if self.uses == 0 else self.price / self.uses


@dataclass
class Decision:
    sub: Subscription
    verdict: str
    reason: str
    short: str = ""   # 카드에 보여 줄 짧은 이유


@dataclass
class AgentResult:
    logs: list = field(default_factory=list)
    decisions: list = field(default_factory=list)
    monthly_total: int = 0
    yearly_total: int = 0
    yearly_saving: int = 0
    upcoming: list = field(default_factory=list)   # [(Decision, 다음 결제일, 남은 일수)]


class SubscriptionDietAgent:
    """목표: 사용자의 구독료를 줄이는 계획 세우기.
    도구(tool) 역할을 하는 메서드를 단계별로 호출하며 스스로 판단합니다."""

    def __init__(self, low_use=1, cancel_cpu=3000, downgrade_cpu=1000, today=None):
        self.low_use = low_use
        self.cancel_cpu = cancel_cpu
        self.downgrade_cpu = downgrade_cpu
        self.today = today or date.today()

    # 도구 1: 파악
    def perceive(self, subs):
        total = sum(s.price for s in subs)
        cats = {}
        for s in subs:
            cats[s.category] = cats.get(s.category, 0) + 1
        msgs = [f"구독 {len(subs)}개, 월 합계 {total:,}원을 확인했습니다."]
        msgs += [f"{c}: {n}개" for c, n in cats.items()]
        missing = [s.name for s in subs if s.price == 0]
        if missing:
            msgs.append(f"요금이 0원인 서비스(다른 멤버십에 포함 등): {', '.join(missing)}")
        return total, msgs

    # 도구 2: 분석
    def analyze(self, subs):
        msgs = []
        for s in sorted(subs, key=lambda x: -(x.cost_per_use or float("inf"))):
            if s.price == 0:
                continue
            if s.cost_per_use is None:
                msgs.append(f"{s.name}: '{s.freq}' — 월 {s.price:,}원이 그대로 나가요")
            else:
                msgs.append(f"{s.name}: 1회 사용당 약 {s.cost_per_use:,.0f}원 ({s.freq} 기준)")
        return msgs

    # 도구 3: 중복 탐지
    def find_overlaps(self, subs):
        groups = {}
        for s in subs:
            if s.category in NO_OVERLAP_CATEGORIES or s.price == 0:
                continue
            groups.setdefault(s.category, []).append(s)
        overlaps = {c: g for c, g in groups.items() if len(g) >= 2}
        msgs = [f"{c} 서비스가 {len(g)}개 겹칩니다: {', '.join(x.name for x in g)}"
                for c, g in overlaps.items()] or ["겹치는 카테고리가 없습니다."]
        return overlaps, msgs

    # 도구 4: 판단
    def decide(self, subs, overlaps):
        decisions = {}
        for s in subs:
            if s.price == 0:
                decisions[s.name] = Decision(s, CHECK, "요금이 0원이에요. 다른 멤버십에 포함된 서비스인지 확인해 보세요", "요금 확인")
        for s in subs:
            if s.name not in decisions and s.uses <= self.low_use:
                decisions[s.name] = Decision(s, CANCEL, f"사용 빈도가 '{s.freq}'이에요. 거의 쓰지 않아요", "거의 안 씀" if s.uses == 0 else f"{s.freq}만 사용")
        for cat, group in overlaps.items():
            alive = [s for s in group if s.name not in decisions]
            if len(alive) < 2:
                continue
            best = min(alive, key=lambda x: x.cost_per_use)
            for s in alive:
                if s is not best:
                    decisions[s.name] = Decision(
                        s, CANCEL,
                        f"{cat.split(' ', 1)[1]} 구독이 겹쳐요. 가장 잘 쓰는 '{best.name}'만 남기고, 필요할 때 번갈아 구독하세요",
                        f"{best.name}랑 겹침")
        for s in subs:
            if s.name in decisions:
                continue
            cpu = s.cost_per_use
            if cpu >= self.cancel_cpu:
                decisions[s.name] = Decision(s, CANCEL, f"1회 이용에 약 {cpu:,.0f}원이 들어요", f"1회 {cpu:,.0f}원")
            elif cpu >= self.downgrade_cpu:
                decisions[s.name] = Decision(s, DOWNGRADE, f"1회 약 {cpu:,.0f}원. 저렴한 요금제나 가족 공유를 고려해 보세요", "요금제 낮추기")
            else:
                decisions[s.name] = Decision(s, KEEP, f"1회 약 {cpu:,.0f}원. 가성비 좋게 쓰고 있어요", "가성비 좋음")
        order = {CANCEL: 0, DOWNGRADE: 1, CHECK: 2, KEEP: 3}
        result = sorted(decisions.values(), key=lambda d: (order[d.verdict], -d.sub.price))
        counts = {v: sum(d.verdict == v for d in result) for v in (KEEP, DOWNGRADE, CANCEL)}
        return result, [f"{v} {n}개" for v, n in counts.items() if n]

    # 도구 5: 실행(해지 안내 + 리마인드 계획)
    def next_pay_date(self, day):
        t = self.today
        y, m = t.year, t.month
        d = min(day, calendar.monthrange(y, m)[1])
        if d < t.day:
            y, m = (y + 1, 1) if m == 12 else (y, m + 1)
            d = min(day, calendar.monthrange(y, m)[1])
        return date(y, m, d)

    def make_plan(self, decisions):
        saving = sum(d.sub.price for d in decisions if d.verdict == CANCEL) * 12
        upcoming = []
        for d in decisions:
            nd = self.next_pay_date(d.sub.pay_day)
            upcoming.append((d, nd, (nd - self.today).days))
        upcoming.sort(key=lambda x: x[2])
        n_cancel = sum(d.verdict == CANCEL for d in decisions)
        msgs = [f"해지 추천 서비스를 정리하면 1년에 {saving:,}원을 아낄 수 있어요.",
                f"해지 추천 {n_cancel}개에 해지 안내 링크를 연결했습니다.",
                "결제 전날 알림을 받을 수 있게 리마인드 일정을 준비했습니다."]
        return saving, upcoming, msgs

    def run(self, subs):
        r = AgentResult()
        r.monthly_total, m1 = self.perceive(subs)
        r.yearly_total = r.monthly_total * 12
        r.logs.append(("🔍 1단계 · 파악", m1))
        r.logs.append(("📊 2단계 · 분석", self.analyze(subs)))
        overlaps, m3a = self.find_overlaps(subs)
        r.decisions, m3b = self.decide(subs, overlaps)
        r.logs.append(("🧠 3단계 · 판단", m3a + m3b))
        r.yearly_saving, r.upcoming, m4 = self.make_plan(r.decisions)
        r.logs.append(("✅ 4단계 · 실행", m4))
        return r


def make_ics(items, today=None):
    """리마인드 캘린더 파일(.ics) 만들기.
    items: [(서비스명, 월 요금, 결제일, 다음 결제일)] → 결제 전날 오전 9시, 매월 반복"""
    today = today or date.today()
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//subscription-diet-agent//KO",
             "CALSCALE:GREGORIAN"]
    for i, (name, price, pay_day, next_pay) in enumerate(items):
        remind = next_pay - timedelta(days=1)
        bymonthday = -1 if pay_day == 1 else pay_day - 1
        start = remind.strftime("%Y%m%d") + "T090000"
        end = remind.strftime("%Y%m%d") + "T091000"
        lines += [
            "BEGIN:VEVENT",
            f"UID:sda-{i}-{today.strftime('%Y%m%d')}@subscription-diet-agent",
            f"DTSTAMP:{today.strftime('%Y%m%d')}T000000",
            f"DTSTART:{start}", f"DTEND:{end}",
            f"RRULE:FREQ=MONTHLY;BYMONTHDAY={bymonthday}",
            f"SUMMARY:[구독 리마인드] 내일 {name} {price:,}원 결제 예정",
            f"DESCRIPTION:계속 쓸지\\, 해지할지 확인해 보세요. 해지 안내: {default_link(name)}",
            "BEGIN:VALARM", "ACTION:DISPLAY", "DESCRIPTION:구독 리마인드", "TRIGGER:PT0M", "END:VALARM",
            "END:VEVENT",
        ]
    lines.append("END:VCALENDAR")
    return "\r\n".join(lines).encode("utf-8")


def dday(n):
    return "오늘" if n == 0 else f"D-{n}"


# ─────────────────────────────────────────────
# 3. 화면 (Streamlit) — PC·모바일 겸용
# ─────────────────────────────────────────────
def main():
    import streamlit as st

    st.set_page_config(page_title="구독 다이어트 에이전트", page_icon="💸", layout="centered")
    st.markdown("""
    <style>
    .block-container {padding-top: 2rem; padding-bottom: 2rem;}
    h1 {font-size: 1.9rem !important;}
    .sum {display:flex; gap:10px; margin:6px 0 4px;}
    .sum div {flex:1; background:#f4f5f7; border-radius:12px; padding:10px; text-align:center;}
    .sum .l {font-size:.8rem; color:#666;}
    .sum .n {font-size:1.15rem; font-weight:700;}
    .save {background:linear-gradient(135deg,#ff7a59,#ff4d6d); color:#fff; border-radius:14px;
           padding:14px; text-align:center; margin:8px 0 10px;}
    .save .l {font-size:.95rem; opacity:.9}
    .save .n {font-size:2rem; font-weight:800;}
    .row {padding:8px 2px; border-bottom:1px solid #eee; font-size:.95rem;}
    .row small {color:#777;}
    .cards {display:grid; grid-template-columns:repeat(auto-fill, minmax(150px, 1fr)); gap:12px; margin:8px 0;}
    .card {aspect-ratio:1/1; border:1px solid #e6e6e6; border-radius:16px; padding:14px 12px;
           display:flex; flex-direction:column; justify-content:space-between; align-items:center;
           text-align:center; background:#fff; box-shadow:0 1px 4px rgba(0,0,0,.05);}
    .card .t {font-size:1.35rem; font-weight:800; line-height:1.2; margin-top:4px; word-break:keep-all;}
    .card .why {font-size:.85rem; color:#e5484d; font-weight:600;}
    .card .date {font-size:.85rem; color:#555;}
    .card a.btn {display:block; width:100%; padding:8px 0; border-radius:10px; background:#ff4d6d;
                 color:#fff !important; text-decoration:none; font-weight:700; font-size:.95rem;}
    .card a.btn.search {background:#888;}
    .card a.btn.home {background:#ff7a59;}
    .card .how {font-size:.7rem; color:#777; line-height:1.3; margin-top:4px;
                display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; overflow:hidden;}
    @media (max-width: 640px) {
      h1 {font-size: 1.5rem !important;}
      .save .n {font-size:1.7rem;}
      .sum .n {font-size:1rem;}
    }
    </style>""", unsafe_allow_html=True)

    ss = st.session_state
    ss.setdefault("data", {})     # 서비스 → {cat, price, freq, day, link}
    ss.setdefault("custom", [])
    ss.setdefault("ver", 0)
    ss.setdefault("result", None)
    all_cats = list(CATEGORIES) + [CUSTOM_CATEGORY]

    def options(cat):
        return ss.custom if cat == CUSTOM_CATEGORY else CATEGORIES[cat]

    def new_row(cat, name, price=0, freq="주 1회", day=1):
        return {"cat": cat, "price": price, "freq": freq, "day": day, "link": default_link(name)}

    # --- 콜백 ---
    def sync_pills():
        chosen = {}
        for cat in all_cats:
            for name in ss.get(f"pills_{cat}", []) or []:
                chosen[name] = cat
        for name in list(ss.data):
            if name not in chosen:
                del ss.data[name]
        for name, cat in chosen.items():
            if name not in ss.data:
                ss.data[name] = new_row(cat, name)
        ss.ver += 1
        ss.result = None

    def apply_edits():
        edits = ss.get(f"editor_{ss.ver}", {}).get("edited_rows", {})
        names = list(ss.data)
        col = {"요금(원)": "price", "한 달 사용": "freq", "결제일": "day", "해지 링크": "link"}
        for i, change in edits.items():
            row = ss.data[names[int(i)]]
            for k, v in change.items():
                if k not in col or v is None:
                    continue
                key = col[k]
                row[key] = int(v) if key in ("price", "day") else str(v).strip()
        ss.ver += 1
        ss.result = None

    def load_sample():
        ss.data = {n: new_row(c, n, p, f, d) for n, c, p, f, d in SAMPLE_DATA}
        for cat in all_cats:
            ss[f"pills_{cat}"] = [n for n, v in ss.data.items() if v["cat"] == cat]
        ss.ver += 1
        ss.result = None

    def clear_all():
        ss.data = {}
        for cat in all_cats:
            ss[f"pills_{cat}"] = []
        ss.ver += 1
        ss.result = None

    def add_custom():
        name = ss.get("custom_name", "").strip()
        if name and name not in ss.custom:
            ss.custom.append(name)
            ss[f"pills_{CUSTOM_CATEGORY}"] = (ss.get(f"pills_{CUSTOM_CATEGORY}") or []) + [name]
            sync_pills()
        ss.custom_name = ""

    # --- 사이드바: 판단 기준 ---
    with st.sidebar:
        st.header("⚙️ 판단 기준")
        st.caption("사용자가 바꿀 수 있는 설정값입니다.")
        low_use = st.number_input("한 달 이 횟수 이하로 쓰면 해지", 0, 10, 1)
        cancel_cpu = st.number_input("1회당 이 금액 이상이면 해지 (원)", 0, 100000, 3000, step=500)
        downgrade_cpu = st.number_input("1회당 이 금액 이상이면 다운그레이드 (원)", 0, 100000, 1000, step=500)

    st.title("💸 구독 다이어트 에이전트")
    st.caption("구독을 고르고 표를 채우면, 에이전트가 분석하고 해지 안내와 리마인드까지 챙겨 드려요.")

    # --- ① 서비스 선택 ---
    st.markdown("**① 이용 중인 서비스 선택**")
    tabs = st.tabs(all_cats)
    for tab, cat in zip(tabs, all_cats):
        with tab:
            if cat == CUSTOM_CATEGORY:
                a, b = st.columns([3, 1])
                a.text_input("이름", key="custom_name", placeholder="예: 리디셀렉트",
                             label_visibility="collapsed")
                b.button("추가", on_click=add_custom, width="stretch")
            if options(cat):
                st.pills(cat, options(cat), selection_mode="multi", key=f"pills_{cat}",
                         on_change=sync_pills, label_visibility="collapsed")
    b1, b2 = st.columns(2)
    b1.button("📋 예시 데이터", on_click=load_sample, width="stretch")
    b2.button("🗑️ 모두 지우기", on_click=clear_all, width="stretch")

    if not ss.data:
        st.info("위에서 서비스를 고르거나 [예시 데이터]를 눌러 보세요.")
        return

    # --- ② 표에 직접 입력 ---
    total_now = sum(v["price"] for v in ss.data.values())
    st.markdown(f"**② 현재 이용 중 {len(ss.data)}개 · 월 {total_now:,}원**")
    rows = [{"서비스": f"{v['cat'].split(' ')[0]} {n}", "가격 확인": price_link(n), "요금(원)": v["price"], "한 달 사용": v["freq"],
             "결제일": v["day"], "해지 링크": v["link"]} for n, v in ss.data.items()]
    st.data_editor(
        rows, key=f"editor_{ss.ver}", on_change=apply_edits, hide_index=True,
        width="stretch", num_rows="fixed",
        column_config={
            "서비스": st.column_config.TextColumn(disabled=True, width=130),
            "가격 확인": st.column_config.LinkColumn(
                width=80, disabled=True, display_text="💰 보기",
                help="공식 가격 페이지예요. 내 요금제 금액을 확인하고 옆 '요금' 칸에 입력하세요."),
            "요금(원)": st.column_config.NumberColumn(width=72, min_value=0, step=100, format="%d"),
            "한 달 사용": st.column_config.SelectboxColumn(
                width=90, options=FREQ_LABELS, required=True,
                help="한 달에 대략 어느 정도 쓰시나요?"),
            "결제일": st.column_config.NumberColumn(width=55, min_value=1, max_value=31, step=1,
                                                 help="매월 결제되는 날짜"),
            "해지 링크": st.column_config.LinkColumn(
                width=140, display_text=r"https?://(?:www\.)?([^/]+)",
                help="google.com 으로 보이면 검색 링크예요. 실제 해지 페이지 주소를 알면 바꿔 넣으세요."),
        })
    customs = [n for n, v in ss.data.items() if v["cat"] == CUSTOM_CATEGORY and "google.com/search" in v["link"]]
    if customs:
        st.warning(f"🔗 {', '.join(customs)}: 해지 페이지가 **여기인가요?** 지금은 검색 링크예요. "
                   "링크를 눌러 확인하고, 맞는 주소가 있으면 '해지 링크' 칸에 붙여 넣어 주세요.")
    st.caption("💰 보기를 눌러 공식 가격을 확인하고 요금 칸에 입력하세요. 서비스를 빼려면 위 버튼을 다시 누르면 됩니다. (예시 금액은 가상 금액)")

    # --- ③ 에이전트 실행 ---
    if st.button("🤖 에이전트 실행", type="primary", width="stretch"):
        subs = [Subscription(n, v["cat"], v["price"], v["freq"], v["day"], v["link"])
                for n, v in ss.data.items()]
        result = SubscriptionDietAgent(low_use, cancel_cpu, downgrade_cpu).run(subs)
        with st.status("에이전트가 생각하는 중…", expanded=True) as box:
            for title, msgs in result.logs:
                box.update(label=title + " 진행 중…")
                st.markdown(f"**{title}**")
                for m in msgs:
                    time.sleep(0.25)
                    st.write("· " + m)
            box.update(label="✅ 분석 완료 · 에이전트 과정 보기", state="complete", expanded=False)
        ss.result = result
    elif ss.result:
        with st.status("✅ 분석 완료 · 에이전트 과정 보기", state="complete", expanded=False):
            for title, msgs in ss.result.logs:
                st.markdown(f"**{title}**")
                for m in msgs:
                    st.write("· " + m)

    r = ss.result
    if not r:
        return

    # --- ④ 결과 ---
    st.markdown(f"""
    <div class="save"><div class="l">🎉 1년 동안 아낄 수 있는 금액</div><div class="n">{r.yearly_saving:,}원</div></div>
    <div class="sum">
      <div><div class="l">현재 월 구독료</div><div class="n">{r.monthly_total:,}원</div></div>
      <div><div class="l">현재 1년 구독료</div><div class="n">{r.yearly_total:,}원</div></div>
    </div>""", unsafe_allow_html=True)

    t1, t2, t3 = st.tabs(["✂️ 해지할까요?", "📋 전체 판정", "⏰ 리마인드"])

    with t1:
        cancels = [(d, nd, dd) for d, nd, dd in r.upcoming if d.verdict == CANCEL]
        if not cancels:
            st.success("해지할 서비스가 없어요. 알뜰하게 구독 중이에요!")
        else:
            cards = []
            for d, nd, dd in cancels:
                s = d.sub
                label, kind = cancel_label(s.name, s.link)
                how = SERVICE_INFO.get(s.name, {}).get("how", "")
                cards.append(
                    f'<div class="card" title="{how}">'
                    f'<div class="t">{s.name}</div>'
                    f'<div class="why">{d.short}</div>'
                    f'<div class="date">다음 결제 {nd.month}/{nd.day} ({dday(dd)})<br>월 {s.price:,}원</div>'
                    f'<a class="btn {kind}" href="{s.link}" target="_blank">{label}</a>'
                    + (f'<div class="how">📍 {how}</div>' if how and kind != "direct" else "")
                    + '</div>')
            st.markdown('<div class="cards">' + "".join(cards) + '</div>', unsafe_allow_html=True)
            st.caption("💡 " + APP_STORE_TIP + " 결제 전날 알림은 ⏰ 리마인드 탭에서 받을 수 있어요.")

    with t2:
        st.markdown("".join(
            f'<div class="row">{d.verdict.split(" ")[0]} <b>{d.sub.name}</b> '
            f'<small>· {d.verdict.split(" ", 1)[1]} · {d.sub.freq}</small><br><small>{d.reason}</small></div>'
            for d in r.decisions), unsafe_allow_html=True)

    with t3:
        st.caption("체크한 서비스는 **결제 전날 오전 9시**에 알림이 오도록 캘린더 일정(매월 반복)을 만들어 드려요.")
        picked = []
        for d, nd, dd in r.upcoming:
            s = d.sub
            default = d.verdict == CANCEL
            if st.checkbox(f"{d.verdict.split(' ')[0]} {s.name} · 매월 {s.pay_day}일 · 다음 결제 {nd.month}/{nd.day} ({dday(dd)})",
                           value=default, key=f"rm2_{s.name}"):
                picked.append((s.name, s.price, s.pay_day, nd))
        st.download_button(
            f"📅 리마인드 {len(picked)}개 캘린더에 추가 (.ics)", data=make_ics(picked),
            file_name="구독_리마인드.ics", mime="text/calendar",
            disabled=not picked, type="primary", width="stretch")
        st.caption("받은 파일을 열면 휴대폰·PC 캘린더(구글, 애플, 아웃룩 등)에 일정이 등록됩니다.")


if __name__ == "__main__":
    main()
