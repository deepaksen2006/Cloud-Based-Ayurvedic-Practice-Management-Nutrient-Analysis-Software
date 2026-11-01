"""Rebuild the source-audited VedAmrit diagrams. Requires Pillow; no network.

SVG and 3840x2160 PNG use the same drawing commands and Segoe UI metrics.
Run: python scripts/generate_vedamrit_flow_diagrams.py
"""
from __future__ import annotations

from html import escape
from math import atan2, cos, sin, pi, hypot
from pathlib import Path
import json
import xml.etree.ElementTree as ET

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output" / "diagrams"
W, H, SCALE = 1920, 1080, 2
INK, MUTED, LINE = "#123F35", "#516C65", "#709389"
PALETTE = {
    "front": ("#E9F7EF", "#147D52"),
    "back": ("#E9F4FA", "#246B90"),
    "ai": ("#E5F7F5", "#087F83"),
    "data": ("#EEEDF9", "#6655A0"),
    "out": ("#FFF3DF", "#AA650B"),
    "local": ("#F1F4F3", "#6A7C76"),
}


def font(size, bold=False):
    path = Path("C:/Windows/Fonts") / ("segoeuib.ttf" if bold else "segoeui.ttf")
    return ImageFont.truetype(str(path), round(size * SCALE))


class Diagram:
    def __init__(self, slug, title, subtitle, letter):
        self.slug, self.nodes, self.texts, self.edges = slug, [], [], []
        self.im = Image.new("RGB", (W * SCALE, H * SCALE), "#F8FCFA")
        self.draw = ImageDraw.Draw(self.im)
        self.svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="1920" height="1080" viewBox="0 0 1920 1080" role="img" aria-labelledby="title desc">',
                    f'<title id="title">{escape(title)}</title>',
                    f'<desc id="desc">{escape(subtitle)}. Audited from local source on 31 October 2026. Solid arrows are implemented paths; dashed arrows are conditional or backend-only. Paired letter markers continue the same flow without crossing other lanes.</desc>']
        self.rect(0, 0, W, 10, "#126747", radius=0)
        self.rect(48, 40, 54, 54, INK, radius=15)
        self.text(75, 52, letter, 27, True, "#FFFFFF", "center")
        self.text(122, 34, title, 37, True)
        self.text(124, 84, subtitle, 19, color=MUTED)
        self.legend()

    def rect(self, x, y, w, h, fill, stroke=None, radius=16, sw=1.3):
        self.svg.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{radius}" fill="{fill}"' + (f' stroke="{stroke}" stroke-width="{sw}"' if stroke else '') + '/>')
        box = tuple(round(v * SCALE) for v in (x, y, x + w, y + h))
        self.draw.rounded_rectangle(box, radius=round(radius * SCALE), fill=fill,
                                    outline=stroke, width=round(sw * SCALE))

    def text(self, x, y, value, size=20, bold=False, color=INK, align="left"):
        f = font(size, bold)
        width = self.draw.textlength(value, font=f) / SCALE
        left = x - width / 2 if align == "center" else x
        assert 0 <= left and left + width <= W, (value, left, width)
        assert 0 <= y and y + size * 1.45 <= H, value
        anchor = "middle" if align == "center" else "start"
        self.svg.append(f'<text x="{x}" y="{y}" font-family="Segoe UI,Arial,sans-serif" font-size="{size}" font-weight="{700 if bold else 400}" fill="{color}" text-anchor="{anchor}" dominant-baseline="text-before-edge">{escape(value)}</text>')
        self.draw.text((round(left * SCALE), round(y * SCALE)), value, font=f, fill=color, anchor="lt")
        self.texts.append(value)
        return width

    def line(self, points, color=LINE, sw=2.2, dashed=False, arrow=True):
        self.svg.append('<polyline points="' + ' '.join(f'{x},{y}' for x, y in points) + f'" fill="none" stroke="{color}" stroke-width="{sw}" stroke-linecap="round" stroke-linejoin="round"' + (' stroke-dasharray="7 6"' if dashed else '') + '/>')
        for (x1, y1), (x2, y2) in zip(points, points[1:]):
            assert x1 == x2 or y1 == y2, points
            if dashed:
                length = hypot(x2-x1, y2-y1)
                for start in range(0, int(length), 13):
                    end = min(start+7, length)
                    self.draw.line(((round((x1+(x2-x1)*start/length)*SCALE), round((y1+(y2-y1)*start/length)*SCALE)),
                                    (round((x1+(x2-x1)*end/length)*SCALE), round((y1+(y2-y1)*end/length)*SCALE))), fill=color, width=round(sw*SCALE))
            else:
                self.draw.line([(round(x1*SCALE), round(y1*SCALE)), (round(x2*SCALE), round(y2*SCALE))], fill=color, width=round(sw*SCALE))
        if arrow:
            (x1, y1), (x2, y2) = points[-2:]
            angle = atan2(y2-y1, x2-x1)
            triangle = [(x2, y2), (x2-10*cos(angle-.42), y2-10*sin(angle-.42)), (x2-10*cos(angle+.42), y2-10*sin(angle+.42))]
            self.svg.append('<polygon points="' + ' '.join(f'{x:.2f},{y:.2f}' for x, y in triangle) + f'" fill="{color}"/>')
            self.draw.polygon([(round(x*SCALE), round(y*SCALE)) for x, y in triangle], fill=color)
        self.edges.append({"points": points, "conditional": dashed, "arrow": arrow})

    def icon(self, x, y, kind, color):
        # Small line icons are drawn as vector geometry, with no emoji/font dependency.
        if kind == "data":
            self.rect(x, y+2, 20, 22, "#FFFFFF", color, 5)
            self.line([(x+4,y+10),(x+16,y+10)], color, 1.4, arrow=False)
            self.line([(x+4,y+17),(x+16,y+17)], color, 1.4, arrow=False)
        elif kind == "ai":
            for dx, dy in ((0,10),(10,0),(20,10),(10,20)):
                self.rect(x+dx, y+dy, 5, 5, color, radius=2)
            self.line([(x+3,y+12),(x+12,y+12),(x+12,y+3)], color, 1.5, arrow=False)
            self.line([(x+12,y+12),(x+22,y+12)], color, 1.5, arrow=False)
        elif kind == "out":
            self.rect(x+2, y, 19, 25, "#FFFFFF", color, 3)
            self.line([(x+6,y+13),(x+10,y+17)], color, 1.8, arrow=False)
            self.line([(x+10,y+17),(x+17,y+8)], color, 1.8, arrow=False)
        elif kind == "back":
            self.rect(x, y+1, 23, 10, "#FFFFFF", color, 3)
            self.rect(x, y+15, 23, 10, "#FFFFFF", color, 3)
        else:
            self.rect(x, y, 24, 26, "#FFFFFF", color, 6)
            self.line([(x+6,y+13),(x+18,y+13)], color, 2.3, arrow=False)
            self.line([(x+12,y+7),(x+12,y+19)], color, 2.3, arrow=False)

    def card(self, id, x, y, w, h, title, body=(), kind="front", size=22, icon=True):
        for previous in self.nodes:
            px, py, pw, ph = previous["box"]
            assert not (x < px+pw and x+w > px and y < py+ph and y+h > py), (id, previous["id"])
        fill, color = PALETTE[kind]
        self.rect(x, y+3, w, h, "#DFEAE5", radius=17)
        self.rect(x, y, w, h, fill, color, radius=17)
        self.rect(x+1, y+15, 4, h-30, color, radius=2)
        tx = x+21+(35 if icon else 0)
        titles = title if isinstance(title, list) else [title]
        total = len(titles)*(size+5) + len(body)*23 + (5 if body else 0)
        top = y+(h-total)/2-1
        assert top >= y+2, (id, total, h)
        if icon:
            self.icon(x+20, top+2, kind, color)
        for t in titles:
            width = self.text(tx, top, t, size, True)
            assert tx+width < x+w-12, (id, t, width, w)
            top += size+5
        if body:
            top += 5
        for t in body:
            width = self.text(x+21, top, t, 17.5, color=MUTED)
            assert width < w-36, (id, t, width, w)
            top += 23
        self.nodes.append({"id": id, "box": [x,y,w,h], "title": titles, "body": list(body), "stage": kind})

    def panel(self, x, y, w, h, number, title, note=""):
        self.rect(x, y, w, h, "#FFFFFF", "#D9E8DF", 22)
        self.text(x+22, y+16, number, 16, True, "#147D52")
        self.text(x+58, y+12, title, 23, True)
        if note:
            self.text(x+22, y+49, note, 16.5, color=MUTED)

    def portal(self, x, y, letter):
        self.rect(x-13, y-13, 26, 26, INK, radius=13)
        self.text(x, y-11, letter, 15, True, "#FFFFFF", "center")

    def legend(self):
        x = 50
        for key, label in (("front","Android"),("back","Backend"),("ai","AI processing"),("data","Storage"),("out","Reports / review"),("local","Local / demo")):
            fill, stroke = PALETTE[key]
            self.rect(x, 122, 16, 16, fill, stroke, 4)
            self.text(x+25, 117, label, 16, color=MUTED)
            x += {"front":150,"back":155,"ai":190,"data":150,"out":225,"local":170}[key]
        self.line([(x+10,130),(x+57,130)], dashed=True)
        self.text(x+68, 117, "Conditional / backend-only", 16, color=MUTED)

    def footer(self, text):
        self.line([(48,1028),(1872,1028)], "#DBE8E2", 1, arrow=False)
        self.text(50, 1040, text, 16, color=MUTED)
        self.text(1705, 1040, "31 OCT 2026", 16, True, MUTED)

    def save(self):
        OUT.mkdir(parents=True, exist_ok=True)
        svg_text = '\n'.join(self.svg + ['</svg>'])
        ET.fromstring(svg_text)
        (OUT / f"{self.slug}.svg").write_text(svg_text, encoding="utf-8")
        self.im.save(OUT / f"{self.slug}.png", optimize=True, dpi=(192,192))
        return {"file":self.slug,"viewbox":[W,H],"png_size":list(self.im.size),"nodes":self.nodes,
                "connector_count":len(self.edges),"text_count":len(self.texts)}


def app_flow():
    d = Diagram("vedamrit-app-flow", "VedAmrit | Complete application journey",
                "Actual Compose routes, patient decisions and feature boundaries", "A")
    d.card("launch",48,185,205,86,"Launch",["Loading route"],size=23)
    d.card("session",295,185,255,86,"Session check",["Refresh saved JWTs?"],kind="back")
    d.card("login",590,185,290,86,"Welcome / Login",["Register → sign in"],size=22)
    d.card("consent",920,185,235,86,"Consent",["If not completed"],size=22)
    d.card("profile",1195,185,280,86,"Patient profile",["Save to Django"],size=22)
    d.card("home",1515,185,357,86,"Patient Home",["Home • Consult • Profile tabs"],size=24)
    for a,b in ((253,295),(550,590),(880,920),(1155,1195),(1475,1515)):
        d.line([(a,228),(b,228)])
    d.text(557,202,"No",14,color=MUTED)
    d.line([(422,185),(422,160),(1692,160),(1692,185)])
    d.rect(650,150,766,24,"#F8FCFA",radius=3)
    d.text(1033,151,"JWT refresh succeeds → resume saved consent / profile / Home step",16,color=MUTED,align="center")
    d.text(925,282,"Completed onboarding steps are skipped. Logout returns to Welcome.",16,color=MUTED)
    # Home navigation bus stops at section boundaries, avoiding screen cards.
    d.line([(1790,271),(1790,322),(350,322)], arrow=False)
    for x in (350,1027,1624):
        d.line([(x,322),(x,346)])
    d.text(62,300,"HOME BRANCHES",15,True,"#147D52")
    d.panel(48,350,630,448,"01","Dosha assessment","Text and confirmed voice choices share native scorers.")
    d.panel(702,350,650,448,"02","Personalized plan & reports","A = synced assessment + saved patient profile")
    d.panel(1376,350,496,448,"03","Medical documents","Local feature; no Django upload or OCR bridge")
    d.card("mode",208,426,310,58,"Select text / voice",size=21,icon=False)
    d.card("text",78,518,250,65,"Text questions",["Prakriti → Vikriti → Agni"],size=20,icon=False)
    d.card("voice",370,518,274,65,"Voice questions*",["Speak → review → confirm"],size=20,icon=False)
    d.line([(363,484),(363,500),(203,500),(203,518)])
    d.line([(363,500),(507,500),(507,518)])
    d.card("scorers",152,616,422,67,"Three scoring engines",["Separate results → patient-scoped stores"],size=21)
    d.line([(203,583),(203,600),(305,600),(305,616)])
    d.line([(507,583),(507,600),(433,600),(433,616)])
    d.card("sync",152,716,422,65,"Summary / Django sync",["Retry or restore latest; then generate"],kind="back",size=20,icon=False)
    d.line([(363,683),(363,716)])
    d.line([(574,746),(640,746)])
    d.portal(654,746,"A")
    d.portal(724,444,"A")
    d.card("request",748,418,266,72,"Generate plan",["Synced input versions"],kind="back",size=20,icon=False)
    d.card("graph",1060,418,266,72,"LangGraph",["Diet + safety + lifestyle"],kind="ai",size=21)
    d.line([(1014,454),(1060,454)])
    d.card("plan",748,544,266,83,"Diet & lifestyle",["Validated draft preview*", "Restore saved plan"],kind="out",size=21,icon=False)
    d.line([(1193,490),(1193,516),(881,516),(881,544)])
    d.card("review",1060,544,266,83,"Doctor review API",["Approve / revise / reject", "Android doctor UI is demo"],kind="back",size=20,icon=False)
    d.line([(1014,585),(1060,585)],dashed=True)
    d.card("pdf",748,678,266,87,"Draft PDF export*",["Eligible dev preview only", "Save → open / share"],kind="out",size=20,icon=False)
    d.line([(881,627),(881,678)],dashed=True)
    d.card("final",1060,678,266,87,"Approved report",["API returns metadata", "No final-PDF byte route"],kind="out",size=20,icon=False)
    d.line([(1193,627),(1193,678)],dashed=True)
    for id,y,title,body,kind in (
        ("file",426,"Pick file / camera",["PDF / JPG / PNG; ≤10 MiB"],"front"),
        ("validate",516,"Validate & preview",["File type / size; image preview"],"front"),
        ("localstore",606,"Save locally",["App files + shared-preference metadata"],"data"),
        ("history",696,"My Medical Documents",["Search / rename / delete; demo viewer"],"local")):
        d.card(id,1404,y,440,67,title,body,kind,size=21)
        if y < 696: d.line([(1624,y+67),(1624,y+90)])
    d.panel(48,822,1304,186,"04","Community Care","Consult tab → directory, hospital discovery and conditional booking")
    d.card("hospitals",78,913,240,65,"Find Hospitals",["City / OSM discovery"],size=19,icon=False)
    d.card("directions",353,913,230,65,"External directions",["Directory API exists"],size=18.5,icon=False)
    d.line([(318,945),(353,945)])
    d.card("doctors",625,913,220,65,"Doctor directory",["Verified → profile"],size=18.5,icon=False)
    d.card("slot",883,913,190,65,"Available slot*",["Request a slot"],size=18,icon=False)
    d.card("appointment",1111,913,213,65,"My Appointments",["View status / cancel"],size=18.5,icon=False)
    d.line([(845,945),(883,945)],dashed=True)
    d.line([(1073,945),(1111,945)],dashed=True)
    d.panel(1376,822,496,186,"05","Other Home branches")
    d.text(1400,878,"Symptoms • Yoga • Reminders",21,True)
    d.text(1400,912,"Ingredient Book • Shopping / cart",20,True)
    d.text(1400,953,"Welcome → Doctor module: local demo",18,color=MUTED)
    d.footer("*Voice & booking are opt-in. Draft display/export is gated. Documents do not supply AI inputs. See linked source audit for details.")
    return d.save()


def backend_flow():
    d = Diagram("vedamrit-backend-ai-flow", "VedAmrit | Backend & agentic data flow",
                "Django REST boundary, canonical Android scores and the actual sequential LangGraph", "B")
    d.card("android",48,202,280,111,"Android app",["Retrofit / OkHttp + JWT", "Native assessment scorers"],size=23)
    d.card("api",375,202,300,111,"Django REST API",["Auth / profile / assessments", "Plans / care / booking / voice"],kind="back",size=22)
    d.card("db",722,202,340,111,"PostgreSQL ORM",["Profile + AssessmentResult", "SQLite is an explicit alternative"],kind="data",size=22)
    d.card("run",1109,202,355,111,"Generation service",["Version checks + idempotent run", "Synchronous graph.invoke()"],kind="back",size=21)
    d.card("local",1511,202,361,111,"Device-only files",["Medical documents / demo history", "No document API or OCR link"],kind="local",size=21)
    d.line([(328,257),(375,257)])
    d.line([(675,257),(722,257)])
    d.line([(1062,257),(1109,257)])
    d.text(55,326,"POST /api/agentic/plans/  •  reads saved profile + latest assessment",17,color=MUTED)
    d.panel(48,388,1392,435,"01","Compiled LangGraph","Logical roles: Agent 1 = canonical assessment/report; Agent 2 = deterministic diet pipeline; Agent 3 = lifestyle RAG")
    d.line([(1286,313),(1286,352),(62,352),(62,512),(76,512)])
    xs = [76,350,624,898,1172]
    # Actual node order runs left-to-right, then right-to-left.
    top = [
        ("canonical","Canonical input",["Normalize; no rescoring"]),
        ("assessment_report","Assessment report",["ReportLab PDF on disk"]),
        ("nutrition","Nutrition context",["Energy / nutrient targets"]),
        ("condition","Condition context",["Explicit user data only"]),
        ("food","Food retrieval",["CSV filters + ranking"]),
    ]
    for x,(id,title,body) in zip(xs,top):
        d.card(id,x,475,238,74,title,body,kind="ai",size=19,icon=False)
    for x in xs[:-1]: d.line([(x+238,512),(x+274,512)])
    second = [
        ("final_response","Final response",["Assemble generated draft"]),
        ("lifestyle","Lifestyle agent",["R: retrieval / fallback"]),
        ("safety","Safety checker",["Pass / review required?"]),
        ("presentation","Diet presentation",["Format Agent 2 output"]),
        ("diet","Diet planning",["Portions; validate / replan"]),
    ]
    for x,(id,title,body) in zip(xs,second):
        d.card(id,x,605,238,74,title,body,kind="ai",size=19,icon=False)
    d.line([(1291,549),(1291,605)])
    d.line([(1172,642),(1136,642)])
    d.line([(898,642),(862,642)])
    d.line([(624,642),(588,642)])
    d.text(591,616,"Yes",14,color=MUTED)
    d.line([(350,642),(314,642)])
    d.portal(561,593,"R")
    d.card("pending",76,735,292,64,"Pending doctor review",["Terminal graph state"],kind="out",size=20,icon=False)
    d.card("blocked",624,735,300,64,"Review response",["Blocked safety → no lifestyle node"],kind="out",size=20,icon=False)
    d.line([(195,679),(195,735)])
    d.line([(743,679),(743,735)])
    d.text(752,696,"No",15,color=MUTED)
    d.line([(624,767),(368,767)])
    d.line([(368,785),(421,785)])
    d.portal(436,785,"S")
    d.text(972,744,"Food data: demo_foods.csv",17,color=MUTED)
    d.text(972,775,"Diet replanner: up to 3 attempts",17,color=MUTED)
    d.panel(1464,388,408,220,"02","Private voice service")
    d.text(1488,444,"Android ↔ /api/voice/*",20,True)
    d.text(1488,479,"Django ↔ loopback FastAPI",20,True)
    d.text(1488,514,"Hindi IndicConformer / English Whisper",17,color=MUTED)
    d.text(1488,543,"TTS + deterministic option matching",17,color=MUTED)
    d.text(1488,572,"User confirms; Android scores the answer",17,color=MUTED)
    d.panel(1464,628,408,195,"03","Lifestyle RAG sources")
    d.text(1488,682,"Book PDFs → LangChain loaders",19,True)
    d.text(1488,715,"Chunks → HF embeddings → Chroma",18,True)
    d.text(1488,749,"Local vector store; unavailable → fallback",17,color=MUTED)
    d.portal(1501,796,"R")
    d.text(1525,784,"Retrieved only by lifestyle node",17,color=MUTED)
    d.portal(62,889,"S")
    d.card("saved",84,867,389,126,"Persisted wellness plan",["AgentRun + WellnessPlan JSON", "Assessment summary / diet / lifestyle", "GET list, detail, status → Android"],kind="data",size=21,icon=False)
    d.card("doctor_api",526,867,379,126,"Assigned doctor APIs",["Verified + active assignment required", "Approve / reject / create revision", "DoctorReview rows; Android UI is demo"],kind="back",size=21,icon=False)
    d.card("metadata",958,867,403,126,"Approved report metadata",["GET /plans/{id}/report/ after approval", "FinalReport + agentic:// reference", "JSON response; no final-PDF stream"],kind="out",size=21,icon=False)
    d.card("draft_pdf",1414,867,458,126,"Separate draft PDF → Android",["GET /plans/{id}/draft-pdf/ + preview header", "Dev flags + lineage / safety gates", "Private copy → Downloads / open / share"],kind="out",size=21,icon=False)
    d.line([(473,930),(526,930)],dashed=True)
    d.line([(905,930),(958,930)],dashed=True)
    d.text(490,1000,"Draft PDF reads persisted plan data; it is a separate export branch, not the approved metadata endpoint.",17,color=MUTED)
    d.footer("Paired R / S markers continue data dependencies. No Firebase integration found. Voice CLI RAG/Ollama are outside the Android path.")
    return d.save()


def hackathon_flow():
    d = Diagram("vedamrit-hackathon-flow", "VedAmrit | Ancient wisdom, connected care",
                "Presentation flow • 10 major blocks • implementation-backed, with conditional paths labeled", "C")
    xs = [48,420,792,1164,1536]
    top = [
        ("launch","Launch",["Restore saved JWT session"],"front"),
        ("login","Login & onboarding",["Register → sign in", "Consent + health profile"],"front"),
        ("home","Patient Home",["Health, wellness and care"],"front"),
        ("assessment","Dosha assessment",["Text or confirmed voice*", "Prakriti • Vikriti • Agni"],"front"),
        ("ai","AI orchestration",["Shared scores → Django", "LangGraph + lifestyle RAG"],"ai"),
    ]
    for x,(id,title,body,kind) in zip(xs,top):
        d.card(id,x,235,336,143,title,body,kind,size=24,icon=False)
    for x in xs[:-1]: d.line([(x+336,306),(x+372,306)],sw=2.8)
    d.text(50,186,"01   BEGIN YOUR WELLNESS JOURNEY",18,True,"#147D52")
    d.card("documents",792,438,336,122,"Medical documents",["File / camera → local history", "OCR is not connected"],kind="local",size=23,icon=False)
    d.line([(960,378),(960,438)])
    d.card("care",420,646,336,156,"Community Care",["Hospital discovery & doctors", "Profile → available slot*", "Request / manage appointment"],size=24,icon=False)
    d.line([(835,378),(835,408),(588,408),(588,646)])
    d.card("personalized",1536,646,336,156,["Personalized diet", "& lifestyle"],["Validated draft preview*", "Saved plan + source evidence"],kind="ai",size=24,icon=False)
    d.card("reports",1164,646,336,156,"Reports",["Assessment + diet + lifestyle", "Versioned saved plan", "Bundled PDFs are examples"],kind="out",size=24,icon=False)
    d.card("delivery",792,646,336,156,"Review / PDF export",["Doctor review: backend APIs", "Approved report: metadata", "Eligible draft PDF: dev only*"],kind="out",size=23,icon=False)
    d.line([(1704,378),(1704,646)],sw=2.8)
    d.line([(1536,724),(1500,724)],sw=2.8)
    d.line([(1164,724),(1128,724)],sw=2.8,dashed=True)
    d.text(1166,600,"02   PERSONALIZED GUIDANCE",18,True,"#087F83")
    d.rect(48,875,1824,120,"#FFFFFF","#D9E8DF",22)
    d.text(74,895,"HOW TO PRESENT IT ACCURATELY",18,True,"#147D52")
    d.text(74,931,"One scoring system for text and voice. Lifestyle retrieval uses local Ayurvedic sources. Medical documents remain a local feature.",22,color=INK)
    d.text(74,964,"*Voice and booking need opt-in configuration. Patient draft visibility/export is gated. Android doctor screens use demo data.",18,color=MUTED)
    d.footer("The 10 blocks condense navigation; restore may skip Login/onboarding. Review and PDF export are separate conditional outcomes.")
    return d.save()


def main():
    results = [app_flow(), backend_flow(), hackathon_flow()]
    # Validate deliverables without starting apps, model workers, or network services.
    for result in results:
        path = OUT / (result["file"] + ".png")
        with Image.open(path) as im:
            im.verify()
        assert result["png_size"] == [3840,2160]
        assert len(result["nodes"]) == len({n["id"] for n in result["nodes"]})
    (OUT / "diagram-validation.json").write_text(json.dumps({
        "audit_date":"2026-10-31", "basis":"working-tree source inspection; not a live deployment certification",
        "checks":["SVG XML parse", "PNG decode", "16:9 dimensions", "unique node IDs", "no card overlap", "text width and canvas bounds"],
        "diagrams":results}, indent=2),encoding="utf-8")
    print(json.dumps([{k:v for k,v in r.items() if k != "nodes"} for r in results],indent=2))


if __name__ == "__main__":
    main()
