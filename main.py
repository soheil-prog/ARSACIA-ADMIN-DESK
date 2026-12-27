# -*- coding: utf-8 -*-
"""ARSACIA ADMIN DESK 1.0 - offline admin workspace prototype."""
import json
import shutil
import sqlite3
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from pathlib import Path
from datetime import datetime
from collections import Counter
import webbrowser
import sys
from contextlib import contextmanager

APP_DIR = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
DATA_DIR = APP_DIR / "data"
DB_PATH = DATA_DIR / "admin_desk.db"
RULES_PATH = DATA_DIR / "rules.json"
LOGO_PATH = APP_DIR / "assets" / "arsacia_logo.png"
VERSION = "1.0.1"

BG = "#090909"
PANEL = "#151515"
PANEL2 = "#242424"
TEXT = "#f4f4f4"
MUTED = "#a6a6a6"
ACCENT = "#ed101b"
WARNING = "#ffbd59"
GREEN = "#65c98b"


def now_text():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


@contextmanager
def db():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    try:
        yield con
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()


def load_rules():
    if not RULES_PATH.exists():
        raise FileNotFoundError("فایل data/rules.json پیدا نشد.")
    with RULES_PATH.open("r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data.get("rules"), list):
        raise ValueError("ساختار فایل قوانین معتبر نیست.")
    return data


def log_action(action, entity_type="system", entity_id=None, details=""):
    with db() as con:
        con.execute("INSERT INTO action_logs(created_at, action, entity_type, entity_id, details) VALUES(?,?,?,?,?)",
                    (now_text(), action, entity_type, entity_id, details))


def init_db():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with db() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS cases(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            player TEXT NOT NULL, player_id TEXT, violation TEXT NOT NULL,
            level INTEGER, details TEXT, status TEXT DEFAULT 'در انتظار بررسی',
            created_at TEXT NOT NULL, complaint_url TEXT)""")
        con.execute("""CREATE TABLE IF NOT EXISTS players(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL, server_id TEXT UNIQUE, level INTEGER,
            respect_current INTEGER, respect_required INTEGER,
            notes TEXT DEFAULT '', created_at TEXT NOT NULL, updated_at TEXT NOT NULL)""")
        con.execute("""CREATE TABLE IF NOT EXISTS action_logs(
            id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT NOT NULL,
            action TEXT NOT NULL, entity_type TEXT, entity_id INTEGER, details TEXT)""")
        con.execute("""CREATE TABLE IF NOT EXISTS app_settings(
            key TEXT PRIMARY KEY, value TEXT NOT NULL)""")
        con.execute("""CREATE TABLE IF NOT EXISTS manual_decisions(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL,
            admin_name TEXT NOT NULL,
            player_name TEXT NOT NULL DEFAULT '',
            player_id TEXT NOT NULL DEFAULT '',
            rule_id TEXT NOT NULL,
            rule_title TEXT NOT NULL,
            player_level TEXT NOT NULL DEFAULT '',
            repeat_count TEXT NOT NULL DEFAULT '',
            punishment TEXT NOT NULL,
            reasoning TEXT NOT NULL,
            disclaimer_accepted INTEGER NOT NULL DEFAULT 0
        )""")
        columns = {r[1] for r in con.execute("PRAGMA table_info(cases)")}
        migrations = {
            "player_ref": "INTEGER", "repeat_count": "INTEGER DEFAULT 1",
            "real_level": "INTEGER", "outcome": "TEXT DEFAULT ''",
            "admin_name": "TEXT DEFAULT ''", "evidence_json": "TEXT DEFAULT '[]'",
            "updated_at": "TEXT"
        }
        for name, typ in migrations.items():
            if name not in columns:
                con.execute(f"ALTER TABLE cases ADD COLUMN {name} {typ}")
        con.execute("CREATE INDEX IF NOT EXISTS idx_cases_status ON cases(status)")
        con.execute("CREATE INDEX IF NOT EXISTS idx_cases_player ON cases(player)")
        con.execute("CREATE INDEX IF NOT EXISTS idx_logs_date ON action_logs(created_at)")
        con.execute("INSERT OR IGNORE INTO app_settings(key,value) VALUES('admin_name','')")
        con.execute("INSERT OR IGNORE INTO app_settings(key,value) VALUES('theme','red_black')")
        con.execute("INSERT OR IGNORE INTO app_settings(key,value) VALUES('demo_mode','1')")


class AdminDesk(tk.Tk):
    def __init__(self):
        super().__init__()
        self.rules_data = load_rules()
        self.rules = self.rules_data.get("sections", []) + self.rules_data["rules"]
        self.title(f"ARSACIA ADMIN DESK | {VERSION}")
        self.geometry("1320x820")
        self.minsize(1080, 700)
        self.configure(bg=BG)
        self.logo = None
        self.current_page = "dashboard"
        self.style = ttk.Style(self)
        self.style.theme_use("clam")
        self.style.configure("Treeview", background=PANEL, foreground=TEXT,
                             fieldbackground=PANEL, rowheight=31, borderwidth=0,
                             font=("Segoe UI", 9))
        self.style.configure("Treeview.Heading", background="#292929", foreground="#fff",
                             font=("Segoe UI", 9, "bold"), relief="flat")
        self.style.map("Treeview", background=[("selected", "#850b12")],
                       foreground=[("selected", "#ffffff")])
        self.style.configure("TCombobox", fieldbackground=PANEL2, background=PANEL2,
                             foreground=TEXT, arrowcolor=TEXT)
        self.build_shell()
        self.show_dashboard()

    def label(self, parent, text, size=10, color=TEXT, bold=False, **kwargs):
        return tk.Label(parent, text=text, bg=kwargs.pop("bg", parent.cget("bg")), fg=color,
                        font=("Segoe UI", size, "bold" if bold else "normal"), **kwargs)

    def button(self, parent, text, command, active=False):
        return tk.Button(parent, text=text, command=command, relief="flat",
                         bg=ACCENT if active else PANEL2, fg="#fff",
                         activebackground="#b80d15", activeforeground="#fff",
                         font=("Segoe UI", 9, "bold"), padx=13, pady=8,
                         cursor="hand2", bd=0, highlightthickness=0)

    def entry(self, parent, var=None, width=None):
        w = tk.Entry(parent, textvariable=var, width=width, font=("Segoe UI", 10),
                     justify="right", bg=PANEL2, fg=TEXT, insertbackground=TEXT,
                     relief="flat", bd=0)
        w.configure(highlightthickness=1, highlightbackground="#343434", highlightcolor=ACCENT)
        return w

    def build_shell(self):
        header = tk.Frame(self, bg="#050505", height=82)
        header.pack(fill="x")
        header.pack_propagate(False)
        if LOGO_PATH.exists():
            try:
                self.logo = tk.PhotoImage(file=str(LOGO_PATH))
                factor = max(1, round(self.logo.width() / 170))
                if factor > 1:
                    self.logo = self.logo.subsample(factor, factor)
                tk.Label(header, image=self.logo, bg="#050505").pack(side="left", padx=20, pady=4)
            except Exception:
                self.label(header, "ARSACIA", 19, ACCENT, True, bg="#050505").pack(side="left", padx=22)
        titlebox = tk.Frame(header, bg="#050505")
        titlebox.pack(side="left", pady=15)
        self.label(titlebox, "ADMIN DESK", 18, TEXT, True, bg="#050505").pack(anchor="w")
        self.label(titlebox, f"MODERATION WORKSPACE  /  VERSION {VERSION}", 8, MUTED, True, bg="#050505").pack(anchor="w")
        self.label(header, "OFFLINE MODE  •  UCP NOT CONNECTED", 9, WARNING, True, bg="#050505").pack(side="right", padx=22)
        tk.Frame(self, bg=ACCENT, height=2).pack(fill="x")
        body = tk.Frame(self, bg=BG)
        body.pack(fill="both", expand=True)
        self.sidebar = tk.Frame(body, bg="#101010", width=220)
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)
        self.label(self.sidebar, "MAIN MENU", 8, "#777", True).pack(anchor="w", padx=18, pady=(22, 12))
        menu = [
            ("▰   داشبورد", self.show_dashboard),
            ("♙   پروفایل بازیکنان", self.show_players),
            ("⌕   بانک قوانین", self.show_rules),
            ("⚖   محاسبه مجازات", self.show_calculator),
            ("✎   مساعد محاسبه قوانین", self.show_manual_decisions),
            ("▤   مدیریت پرونده‌ها", self.show_cases),
            ("✓   بررسی مدارک", self.show_evidence),
            ("◷   تاریخچه اقدامات", self.show_logs),
            ("▥   گزارش‌ها و آمار", self.show_reports),
            ("▣   پشتیبان‌گیری", self.show_backup),
            ("⚙   تنظیمات و راهنما", self.show_settings),
        ]
        for title, fn in menu:
            b = tk.Button(self.sidebar, text=title, command=fn, anchor="w", relief="flat",
                          bg="#101010", fg="#eee", activebackground="#2a0b0d",
                          activeforeground="#ff4b54", font=("Segoe UI", 9, "bold"),
                          padx=15, pady=10, cursor="hand2", bd=0)
            b.pack(fill="x", padx=8, pady=2)
        tk.Frame(self.sidebar, bg="#333", height=1).pack(fill="x", padx=15, pady=15)
        profile = tk.Frame(self.sidebar, bg="#191919", padx=10, pady=9)
        profile.pack(side="bottom", fill="x", padx=10, pady=(5, 10))
        self.label(profile, "DEVELOPER PROFILE", 8, ACCENT, True, bg="#191919").pack(anchor="w")
        self.label(profile, "Forum ID: 0Soheil0", 9, TEXT, True, bg="#191919").pack(anchor="w", pady=(5, 1))
        self.label(profile, "Game ID: TheLost", 9, TEXT, True, bg="#191919").pack(anchor="w")
        self.label(self.sidebar, "ARSACIA ADMIN DESK", 8, "#777", True).pack(side="bottom", pady=8)
        self.content = tk.Frame(body, bg=BG)
        self.content.pack(side="left", fill="both", expand=True, padx=24, pady=22)
        footer = tk.Label(self, text="ابزار مستقل و آفلاین — تصمیم نهایی و اعمال مجازات فقط با ادمین و طبق قوانین رسمی",
                          bg="#050505", fg="#929292", anchor="e", padx=18, pady=8,
                          font=("Segoe UI", 8))
        footer.pack(fill="x")

    def clear(self):
        for w in self.content.winfo_children():
            w.destroy()

    def heading(self, title, subtitle=""):
        self.label(self.content, title, 21, TEXT, True).pack(anchor="e", pady=(0, 4))
        if subtitle:
            self.label(self.content, subtitle, 9, MUTED).pack(anchor="e", pady=(0, 15))

    def card(self, parent, title, value, note=""):
        f = tk.Frame(parent, bg=PANEL, padx=16, pady=14)
        self.label(f, title, 9, MUTED).pack(anchor="e")
        self.label(f, str(value), 21, ACCENT, True).pack(anchor="e", pady=5)
        if note:
            self.label(f, note, 8, MUTED).pack(anchor="e")
        return f

    def get_setting(self, key, default=""):
        with db() as con:
            row = con.execute("SELECT value FROM app_settings WHERE key=?", (key,)).fetchone()
        return row[0] if row else default

    def set_setting(self, key, value):
        with db() as con:
            con.execute("INSERT INTO app_settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                        (key, str(value)))
        log_action("تغییر تنظیمات", "setting", None, key)

    def show_dashboard(self):
        self.current_page = "dashboard"
        self.clear()
        self.heading("داشبورد مدیریتی", "نمای کلی وضعیت ابزار و دسترسی سریع به بخش‌های اصلی")
        with db() as con:
            players = con.execute("SELECT COUNT(*) FROM players").fetchone()[0]
            cases = con.execute("SELECT COUNT(*) FROM cases").fetchone()[0]
            pending = con.execute("SELECT COUNT(*) FROM cases WHERE status='در انتظار بررسی'").fetchone()[0]
            logs = con.execute("SELECT COUNT(*) FROM action_logs").fetchone()[0]
        row = tk.Frame(self.content, bg=BG)
        row.pack(fill="x", pady=8)
        for title, val, note in [("قوانین بارگذاری‌شده", len(self.rules), "از فایل قوانین محلی"),
                                 ("پروفایل بازیکنان", players, "ذخیره‌شده روی این رایانه"),
                                 ("کل پرونده‌ها", cases, "پرونده‌های ثبت‌شده"),
                                 ("در انتظار بررسی", pending, "نیازمند پیگیری")]:
            self.card(row, title, val, note).pack(side="left", fill="both", expand=True, padx=5)
        quick = tk.Frame(self.content, bg=PANEL, padx=18, pady=18)
        quick.pack(fill="x", pady=15)
        self.label(quick, "دسترسی سریع", 13, TEXT, True).pack(anchor="e", pady=(0, 10))
        actions = tk.Frame(quick, bg=PANEL)
        actions.pack(fill="x")
        for txt, fn in [("ثبت پرونده", self.case_dialog), ("افزودن بازیکن", self.player_dialog),
                        ("جست‌وجوی قانون", self.show_rules), ("گزارش‌ها", self.show_reports)]:
            self.button(actions, txt, fn, txt == "ثبت پرونده").pack(side="right", padx=4)
        recent = tk.Frame(self.content, bg=PANEL, padx=16, pady=14)
        recent.pack(fill="both", expand=True, pady=6)
        self.label(recent, "آخرین اقدامات", 12, TEXT, True).pack(anchor="e", pady=(0, 8))
        with db() as con:
            rows = con.execute("SELECT created_at,action,entity_type,details FROM action_logs ORDER BY id DESC LIMIT 7").fetchall()
        if not rows:
            self.label(recent, "هنوز اقدامی ثبت نشده است.", 9, MUTED).pack(anchor="e")
        for r in rows:
            self.label(recent, f"{r['created_at']}   |   {r['action']}   |   {r['details'] or ''}", 9, MUTED).pack(anchor="e", pady=3)
        note = tk.Frame(self.content, bg="#2b261b", padx=14, pady=10)
        note.pack(fill="x", pady=8)
        self.label(note, "نسخه ۱.۰ مستقل و آفلاین است؛ به UCP وصل نیست. بانک قوانین از فایل ارسالی ساخته شده و ممکن است آخرین نسخه رسمی نباشد.", 9, WARNING).pack(anchor="e")

    def tree(self, parent, columns, headings, widths=None):
        frame = tk.Frame(parent, bg=BG)
        frame.pack(fill="both", expand=True)
        t = ttk.Treeview(frame, columns=columns, show="headings", selectmode="browse")
        for i, (col, title) in enumerate(zip(columns, headings)):
            t.heading(col, text=title)
            t.column(col, width=(widths[i] if widths else 120), anchor="center")
        sy = ttk.Scrollbar(frame, orient="vertical", command=t.yview)
        sx = ttk.Scrollbar(frame, orient="horizontal", command=t.xview)
        t.configure(yscrollcommand=sy.set, xscrollcommand=sx.set)
        t.grid(row=0, column=0, sticky="nsew")
        sy.grid(row=0, column=1, sticky="ns")
        sx.grid(row=1, column=0, sticky="ew")
        frame.rowconfigure(0, weight=1); frame.columnconfigure(0, weight=1)
        return t

    def show_players(self):
        self.current_page = "players"
        self.clear()
        self.heading("پروفایل بازیکنان", "ثبت و نگهداری اطلاعاتی که ادمین مجاز به ثبت آن است؛ داده‌ها فقط محلی هستند.")
        bar = tk.Frame(self.content, bg=PANEL, padx=10, pady=10)
        bar.pack(fill="x", pady=(0, 10))
        q = tk.StringVar()
        self.label(bar, "جست‌وجو بر اساس نام یا ID", 8, MUTED).pack(anchor="e")
        e = self.entry(bar, q); e.pack(fill="x", pady=5)
        actions = tk.Frame(bar, bg=PANEL); actions.pack(fill="x")
        self.button(actions, "افزودن بازیکن", self.player_dialog, True).pack(side="right", padx=3)
        t = self.tree(self.content, ("id","name","sid","level","respect","updated"),
                      ("شناسه داخلی","نام بازیکن","Server ID","Level","Respect","آخرین بروزرسانی"),
                      (90,220,130,90,120,170))
        def refresh(*_):
            t.delete(*t.get_children())
            with db() as con:
                rows=con.execute("SELECT * FROM players WHERE username LIKE ? OR COALESCE(server_id,'') LIKE ? ORDER BY id DESC",
                                 (f"%{q.get()}%",f"%{q.get()}%")).fetchall()
            for r in rows:
                respect=f"{r['respect_current'] or 0}/{r['respect_required'] or 0}"
                t.insert("","end",iid=str(r['id']),values=(r['id'],r['username'],r['server_id'] or "—",r['level'] or "—",respect,r['updated_at']))
        def selected():
            sel=t.selection(); return int(sel[0]) if sel else None
        def edit():
            pid=selected()
            if pid is None: messagebox.showwarning("انتخاب بازیکن","ابتدا یک بازیکن را انتخاب کن."); return
            with db() as con: r=con.execute("SELECT * FROM players WHERE id=?",(pid,)).fetchone()
            self.player_dialog(r, refresh)
        def delete():
            pid=selected()
            if pid is None: return
            if not messagebox.askyesno("حذف پروفایل","پروفایل حذف شود؟ پرونده‌های مرتبط حذف نمی‌شوند."): return
            with db() as con: con.execute("DELETE FROM players WHERE id=?",(pid,))
            log_action("حذف پروفایل بازیکن","player",pid)
            refresh()
        self.button(actions,"ویرایش",edit).pack(side="right",padx=3)
        self.button(actions,"حذف",delete).pack(side="right",padx=3)
        self.button(actions,"تازه‌سازی",refresh).pack(side="left",padx=3)
        q.trace_add("write",refresh); t.bind("<Double-1>",lambda e:edit()); refresh()

    def player_dialog(self, record=None, on_saved=None):
        d=tk.Toplevel(self); d.title("پروفایل بازیکن"); d.geometry("480x540"); d.configure(bg=BG); d.transient(self); d.grab_set()
        self.label(d,"اطلاعات بازیکن",16,TEXT,True).pack(anchor="e",padx=20,pady=(18,12))
        fields={}
        values={"username":record['username'] if record else "","server_id":record['server_id'] if record else "",
                "level":record['level'] if record else "","respect_current":record['respect_current'] if record else "",
                "respect_required":record['respect_required'] if record else ""}
        labels=[("username","نام بازیکن"),("server_id","Server ID"),("level","Level"),("respect_current","Respect فعلی"),("respect_required","Respect موردنیاز")]
        for key,title in labels:
            self.label(d,title,9,MUTED).pack(anchor="e",padx=22,pady=(7,2))
            v=tk.StringVar(value="" if values[key] is None else str(values[key])); fields[key]=v
            self.entry(d,v).pack(fill="x",padx=22,ipady=7)
        self.label(d,"یادداشت داخلی",9,MUTED).pack(anchor="e",padx=22,pady=(7,2))
        note=tk.Text(d,height=4,bg=PANEL2,fg=TEXT,insertbackground=TEXT,relief="flat",wrap="word")
        note.pack(fill="x",padx=22)
        if record and record['notes']: note.insert("1.0",record['notes'])
        def save():
            name=fields['username'].get().strip()
            if not name: messagebox.showerror("ورودی ناقص","نام بازیکن الزامی است.",parent=d); return
            try:
                level=int(fields['level'].get()) if fields['level'].get().strip() else None
                rc=int(fields['respect_current'].get()) if fields['respect_current'].get().strip() else None
                rr=int(fields['respect_required'].get()) if fields['respect_required'].get().strip() else None
                if level is not None and level<1: raise ValueError
                if rc is not None and rc<0 or rr is not None and rr<0: raise ValueError
            except ValueError: messagebox.showerror("ورودی نامعتبر","Level و Respect باید عدد معتبر و غیرمنفی باشند.",parent=d); return
            sid=fields['server_id'].get().strip() or None
            try:
                with db() as con:
                    if record:
                        con.execute("UPDATE players SET username=?,server_id=?,level=?,respect_current=?,respect_required=?,notes=?,updated_at=? WHERE id=?",
                                    (name,sid,level,rc,rr,note.get('1.0','end').strip(),now_text(),record['id']))
                        pid=record['id']; action="ویرایش پروفایل بازیکن"
                    else:
                        cur=con.execute("INSERT INTO players(username,server_id,level,respect_current,respect_required,notes,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)",
                                        (name,sid,level,rc,rr,note.get('1.0','end').strip(),now_text(),now_text()))
                        pid=cur.lastrowid; action="ثبت پروفایل بازیکن"
            except sqlite3.IntegrityError: messagebox.showerror("شناسه تکراری","این Server ID قبلاً ثبت شده است.",parent=d); return
            log_action(action,"player",pid,name); d.destroy()
            if on_saved: on_saved()
            elif self.current_page=="players": self.show_players()
        self.button(d,"ذخیره پروفایل",save,True).pack(anchor="e",padx=22,pady=18)

    def show_rules(self):
        self.current_page="rules"; self.clear()
        self.heading("بانک قوانین و مقررات",f"{len(self.rules)} عنوان استخراج‌شده از متن قوانین ارسالی؛ متن اصلی هر بند نگهداری شده است.")
        top=tk.Frame(self.content,bg=PANEL,padx=12,pady=10); top.pack(fill="x",pady=(0,10))
        q=tk.StringVar(); self.label(top,"جست‌وجو در عنوان، بخش و متن کامل قانون",8,MUTED).pack(anchor="e")
        self.entry(top,q).pack(fill="x",pady=5)
        body=tk.Frame(self.content,bg=BG); body.pack(fill="both",expand=True)
        left=tk.Frame(body,bg=PANEL,width=360); left.pack(side="right",fill="y",padx=(10,0)); left.pack_propagate(False)
        self.label(left,"فهرست قوانین",11,TEXT,True).pack(anchor="e",padx=12,pady=10)
        lf=tk.Frame(left,bg=PANEL); lf.pack(fill="both",expand=True,padx=8,pady=6)
        lb=tk.Listbox(lf,bg="#101010",fg=TEXT,selectbackground="#850b12",selectforeground="#fff",relief="flat",font=("Segoe UI",9),justify="right",activestyle="none")
        sb=ttk.Scrollbar(lf,orient="vertical",command=lb.yview); lb.configure(yscrollcommand=sb.set); lb.pack(side="left",fill="both",expand=True); sb.pack(side="right",fill="y")
        right=tk.Frame(body,bg=PANEL,padx=16,pady=14); right.pack(side="left",fill="both",expand=True)
        title=self.label(right,"یک قانون را انتخاب کن",15,ACCENT,True); title.pack(anchor="e",fill="x")
        meta=self.label(right,"",8,MUTED); meta.pack(anchor="e",pady=5)
        txt=tk.Text(right,wrap="word",bg="#101010",fg=TEXT,relief="flat",font=("Segoe UI",9),padx=12,pady=12)
        sc=ttk.Scrollbar(right,orient="vertical",command=txt.yview); txt.configure(yscrollcommand=sc.set); txt.pack(side="left",fill="both",expand=True); sc.pack(side="right",fill="y")
        filtered=[]
        def detail(r):
            title.config(text=r['title']); meta.config(text=f"{r['section']}  |  خطوط منبع: {r['source_lines'][0]} تا {r['source_lines'][1]}  |  {'محاسبه سطحی فعال' if r.get('punishment_engine')=='level_bands' else 'نیازمند بررسی دستی'}")
            txt.configure(state="normal"); txt.delete("1.0","end")
            txt.insert("end",r['text'] or "متن جداگانه‌ای برای این عنوان ثبت نشده است.")
            txt.insert("end","\n\n--- یادآوری سامانه ---\n")
            txt.insert("end","این متن از فایل قوانین ارسالی استخراج شده است. اگر برای بند مجازات ساختاریافته ثبت نشده، برنامه مجازات را حدس نمی‌زند و بررسی دستی لازم است.")
            txt.configure(state="disabled")
        def refresh(*_):
            nonlocal filtered
            query=q.get().casefold().strip(); filtered=[]; lb.delete(0,"end")
            for r in self.rules:
                hay=(r['section']+' '+r['title']+' '+r['text']).casefold()
                if not query or query in hay:
                    filtered.append(r); lb.insert("end",f"{r['title']}  |  {r['section']}")
            if filtered: lb.selection_set(0); detail(filtered[0])
            else: title.config(text="نتیجه‌ای پیدا نشد"); meta.config(text=""); txt.configure(state="normal"); txt.delete("1.0","end"); txt.configure(state="disabled")
        def choose(_):
            if lb.curselection(): detail(filtered[lb.curselection()[0]])
        q.trace_add("write",refresh); lb.bind("<<ListboxSelect>>",choose); refresh()

    def show_calculator(self):
        self.current_page = "calculator"
        self.clear()
        self.heading(
            "محاسبه و تعیین مجازات",
            "در این صفحه جدول‌های سطحی مشخص محاسبه می‌شوند؛ برای سایر قوانین از «مساعد محاسبه قوانین» در منوی سمت چپ استفاده کن."
        )

        usable = [r for r in self.rules if r.get("punishment_engine") == "level_bands"]
        auto = tk.Frame(self.content, bg=PANEL, padx=16, pady=10)
        auto.pack(fill="x", pady=(0, 9))
        self.label(auto, "محاسبه خودکار قوانین دارای جدول مشخص", 10, TEXT, True).pack(anchor="e")
        self.label(auto, "نتیجه فقط بر اساس جدول موجود در بانک قوانین محاسبه می‌شود.", 8, MUTED).pack(anchor="e", pady=(2, 5))
        choice = tk.StringVar(value=usable[0]["title"] if usable else "")
        ttk.Combobox(auto, textvariable=choice, values=[r["title"] for r in usable],
                     state="readonly", justify="right").pack(fill="x", pady=2)
        level = tk.StringVar()
        self.label(auto, "سطح واقعی بازیکن (بر اساس Respect Points)", 8, MUTED).pack(anchor="e", pady=(5, 1))
        self.entry(auto, level).pack(fill="x", ipady=5)
        auto_result = tk.Label(auto, text="سطح را وارد کن و دکمه محاسبه را بزن.",
                               bg=PANEL2, fg=TEXT, font=("Segoe UI", 9),
                               justify="right", anchor="e", padx=10, pady=7)
        auto_result.pack(fill="x", pady=6)

        def calculate_auto():
            try:
                n = int(level.get().strip())
                if n < 1:
                    raise ValueError
            except ValueError:
                messagebox.showerror("ورودی نامعتبر", "سطح باید عدد صحیح بزرگ‌تر از صفر باشد.", parent=self)
                return
            r = next((x for x in usable if x["title"] == choice.get()), None)
            band = next((b for b in r.get("levels", [])
                         if n >= b["min"] and (b["max"] is None or n <= b["max"])), None) if r else None
            if band:
                auto_result.config(text=f"قانون: {r['title']}\nسطح واقعی: {n}\nنتیجه جدول: {band['value']} {band['unit']}\n\nتکرار و شرایط خاص باید جداگانه بررسی شوند؛ تصمیم نهایی با ادمین است.")
            else:
                auto_result.config(text="برای این سطح بازه‌ای در بانک قوانین ثبت نشده؛ بررسی دستی لازم است.")

        self.button(auto, "محاسبه خودکار", calculate_auto, True).pack(anchor="e")

        self.label(self.content, "برای قوانین دیگر از صفحه «مساعد محاسبه قوانین» استفاده کن؛ این صفحه فرم‌های اختصاصی و پیشنهاد مجازات دارد.", 9, WARNING).pack(anchor="e", pady=(8, 0))

    def show_manual_decisions(self):
        """Rule-specific guided punishment assistant. It never asks the admin to invent a penalty."""
        self.current_page = "manual_decisions"
        self.clear()
        self.heading("مساعد محاسبه قوانین", "انتخاب تخلف، تکمیل اطلاعات اختصاصی و دریافت مجازات پیشنهادی بر اساس متن قوانین")

        # Each scenario is a distinct rule path. Fields differ by scenario on purpose.
        specs = {
            "rule_001": ("معامله اموال/اکانت با پول واقعی", ["انجام معامله یا پیشنهاد آن", "ارسال مدرک جعلی برای این گزارش"]),
            "rule_002": ("انتقال یا خرید و فروش اکانت", ["انتقال/خرید/فروش حساب"]),
            "rule_003": ("امنیت حساب", ["دزدیدن یا تلاش برای دزدیدن حساب"]),
            "rule_004": ("چندین حساب / رفرال", ["سوءاستفاده از رفرال خود"]),
            "rule_005": ("اشتراک‌گذاری حساب", ["اشتراک حساب با فرد دارای محرومیت / حساب مرتبط با متخلف"]),
            "rule_006": ("عدم فعالیت", ["کمتر از ۲۰ ساعت فعالیت در ماه"]),
            "rule_007": ("تقلب", ["استفاده یا نگهداری Cheat", "تقلب برای آزار بازیکنان/آسیب به سرور"]),
            "rule_008": ("مود غیرمجاز", ["مود ایجادکننده برتری"]),
            "rule_009": ("کنترل سیستم", ["رد یا مختل کردن Check PC", "پنهان‌سازی/داشتن فایل تقلب"]),
            "rule_010": ("سوءاستفاده از باگ", ["سوءاستفاده معمولی", "سوءاستفاده برای پول/سرقت اموال/ایجاد خسارت"]),
            "rule_011": ("تبلیغات", ["تبلیغ سرور/مجموعه دیگر"]),
            "rule_012": ("کلاهبرداری با اموال", ["کلاهبرداری یا تلاش با اموال داخل بازی"]),
            "rule_013": ("کلاهبرداری بدون اموال", ["کلاهبرداری غیرمالی", "کلاهبرداری در مسابقه"]),
            "rule_014": ("توهین به شهروندان", ["توهین در چت/محیط شهروندان"]),
            "rule_015": ("میکروفون", ["فحاشی/آلودگی صوتی در مکان عمومی", "پخش موسیقی با میکروفون", "فحاشی در مکان غیرعمومی"]),
            "rule_016": ("توهین به ادمین یا سرور", ["تمسخر/توهین با شدت کم", "توهین با شدت زیاد"]),
            "rule_017": ("توهین به لیدر یا هلپر", ["تمسخر/توهین با شدت کم"]),
            "rule_018": ("اسپم", ["تکرار ۶ بار یا بیشتر / پر کردن چت"]),
            "rule_019": ("Non-RP", ["رفتار Non-RP"]),
            "rule_020": ("Kamikaze", ["کشتار دسته‌جمعی / Kamikaze"]),
            "rule_021": ("Live و چت Event", ["شوخی شدید/لحن آزاردهنده/اسپم"]),
            "rule_022": ("نام اکانت یا کلن", ["نام نامناسب اکانت", "نام نامناسب کلن", "رد تغییر نام توسط بازیکن"]),
            "rule_023": ("دستور /report", ["استفاده نامرتبط از report", "درخواست شخصی با report"]),
            "rule_024": ("دستور /newbie", ["استفاده نامرتبط از newbie", "تمسخر/توهین شدید در گفتگو"]),
            "rule_025": ("درخواست رفع محرومیت", ["درخواست آزاردهنده یا دارای زبان نامناسب"]),
            "rule_026": ("ایجاد مزاحمت", ["مزاحمت در رانندگی", "مزاحمت عمومی", "درخواست شخصی از ادمین در حال وظیفه", "مزاحمت با وسیله نقلیه", "سایر مورد دارای مجازات ۷ روزه"]),
            "rule_027": ("مسابقات Event", ["استفاده بی‌دلیل از stopevent", "اخلال در مسابقه", "فیلم‌برداری نکردن شرکت‌کننده/برگزارکننده", "سوءاستفاده از دستورات Event", "نداشتن مدرک پرداخت جایزه", "ناداوری/انتخاب زودهنگام برنده", "تخلف دارای توالی Kick/Warn/7 روز"]),
            "rule_028": ("Boombox", ["تخلف مربوط به Boombox"]),
            "rule_029": ("مدارک", ["جعل مدرک", "شکایت بی‌مورد", "مدرک قدیمی‌تر از ۷ روز / مدرک غیرمجاز"]),
            "rule_030": ("مسابقات (بند تکراری/بدون متن)", ["متن این بند در فایل منبع خالی است"]),
            "rule_031": ("تهدید و باج‌گیری", ["تهدید یا باج‌گیری"]),
            "rule_032": ("شکایت از کارکنان", ["ثبت شکایت از اقدام یا مجازات کارمند"]),
        }

        level_rules = {"rule_007", "rule_011", "rule_012", "rule_014", "rule_019", "rule_020"}
        repeat_rules = {"rule_003", "rule_007", "rule_011", "rule_012", "rule_014", "rule_015", "rule_016", "rule_023", "rule_025", "rule_028"}
        rules = [r for r in self.rules_data.get("rules", []) if r.get("id") in specs]
        options = {f"{r['section']} | {r['title']}": r for r in rules}

        outer = tk.Frame(self.content, bg=BG)
        outer.pack(fill="both", expand=True)
        canvas = tk.Canvas(outer, bg=BG, highlightthickness=0)
        scroll = ttk.Scrollbar(outer, orient="vertical", command=canvas.yview)
        inner = tk.Frame(canvas, bg=BG)
        inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        window_id = canvas.create_window((0, 0), window=inner, anchor="nw", width=1000)
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(window_id, width=e.width))
        canvas.configure(yscrollcommand=scroll.set)
        canvas.pack(side="left", fill="both", expand=True); scroll.pack(side="right", fill="y")

        form = tk.Frame(inner, bg=PANEL, padx=14, pady=12); form.pack(fill="x", pady=(0, 10))
        self.label(form, "اطلاعات پرونده", 11, ACCENT, True).pack(anchor="e")
        top = tk.Frame(form, bg=PANEL); top.pack(fill="x", pady=5)
        def add_entry(parent, title, default="", width=18):
            cell=tk.Frame(parent,bg=PANEL); cell.pack(side="right",fill="x",expand=True,padx=4)
            self.label(cell,title,8,MUTED).pack(anchor="e")
            v=tk.StringVar(value=default); self.entry(cell,v,width).pack(fill="x",ipady=5,pady=3)
            return v
        player=add_entry(top,"نام بازیکن")
        pid=add_entry(top,"Player ID")
        admin=add_entry(top,"نام ادمین",self.get_setting("admin_name"))

        pick = tk.Frame(form,bg=PANEL); pick.pack(fill="x",pady=4)
        self.label(pick,"قانون",8,MUTED).pack(anchor="e")
        rule_var=tk.StringVar(value=next(iter(options),""))
        rule_box=ttk.Combobox(pick,textvariable=rule_var,values=list(options),state="readonly",justify="right")
        rule_box.pack(fill="x",pady=3)
        self.label(form,"نوع / حالت تخلف",8,MUTED).pack(anchor="e")
        scenario_var=tk.StringVar()
        scenario_box=ttk.Combobox(form,textvariable=scenario_var,state="readonly",justify="right")
        scenario_box.pack(fill="x",pady=3)

        dynamic=tk.Frame(form,bg=PANEL); dynamic.pack(fill="x",pady=4)
        vars_by_name={}
        result=tk.Label(inner,text="پس از تکمیل اطلاعات، روی «محاسبه مجازات» بزن.",bg="#202020",fg=TEXT,
                        font=("Segoe UI",10,"bold"),justify="right",anchor="e",padx=12,pady=12,wraplength=960)
        result.pack(fill="x",pady=(0,8))
        current_result={"punishment":"","reason":"","rule":None,"level":"","repeat":""}

        def build_fields(*_):
            for w in dynamic.winfo_children(): w.destroy()
            vars_by_name.clear()
            label=rule_var.get(); rule=options.get(label)
            if not rule: return
            rid=rule["id"]
            title, scenarios=specs[rid]
            scenario_box.configure(values=scenarios)
            if scenario_var.get() not in scenarios:
                scenario_var.set(scenarios[0])
            fields=[]
            if rid in level_rules or (rid=="rule_029" and scenario_var.get()=="جعل مدرک"):
                fields.append(("level","سطح فعلی بازیکن قبل از بررسی RP","number"))
                fields.append(("respect_current","Respect فعلی","number"))
                fields.append(("respect_required","Respect موردنیاز برای سطح بعد","number"))
            if rid in repeat_rules or (rid=="rule_026" and scenario_var.get() in ("درخواست شخصی از ادمین در حال وظیفه","مزاحمت با وسیله نقلیه")) or (rid=="rule_027" and scenario_var.get() in ("اخلال در مسابقه","تخلف دارای توالی Kick/Warn/7 روز")) or (rid=="rule_029" and scenario_var.get()=="جعل مدرک") or (rid=="rule_024" and scenario_var.get()=="تمسخر/توهین شدید در گفتگو"):
                fields.append(("repeat","شماره وقوع تخلف (بار اول = 1)","number"))
            if rid=="rule_015" and scenario_var.get()=="فحاشی/آلودگی صوتی در مکان عمومی": fields.append(("public_count","تعداد افراد حاضر در مکان (حداقل ۵ نفر)","number"))
            if rid=="rule_016": fields.append(("severity","شدت توهین","choice:کم|زیاد"))
            if rid=="rule_009": fields.append(("faction","وضعیت عضویت","choice:سایر|دسته ویژه/ملایم"))
            if rid=="rule_022" and scenario_var.get() in ("نام نامناسب اکانت","نام نامناسب کلن"):
                fields.append(("refused","آیا بازیکن تغییر نام را رد کرده؟","choice:خیر|بله"))
            if rid=="rule_029" and scenario_var.get().startswith("مدرک قدیمی"):
                fields.append(("age","سن مدرک به روز","number"))
                fields.append(("source","مدرک توسط چه کسی تهیه شده؟","choice:شاکی|شخص دیگر"))
                fields.append(("exception","آیا مدرک مربوط به تقلب/تجارت غیرقانونی/مود غیرمجاز است؟","choice:خیر|بله"))
            for key,title_,kind in fields:
                cell=tk.Frame(dynamic,bg=PANEL); cell.pack(side="right",fill="x",expand=True,padx=4)
                self.label(cell,title_,8,MUTED).pack(anchor="e")
                v=tk.StringVar(value="1" if key=="repeat" else "")
                if kind.startswith("choice:"):
                    vals=kind.split(":",1)[1].split("|")
                    widget=ttk.Combobox(cell,textvariable=v,values=vals,state="readonly",justify="right")
                    v.set(vals[0])
                else: widget=self.entry(cell,v)
                widget.pack(fill="x",ipady=4,pady=3)
                vars_by_name[key]=v
            # scenario changes can alter the required fields
            scenario_box.bind("<<ComboboxSelected>>", lambda e: build_fields_for_scenario())
        def build_fields_for_scenario():
            # Rebuild only the dynamic controls while preserving rule selection.
            build_fields()
        rule_box.bind("<<ComboboxSelected>>",build_fields)
        build_fields()

        def calculate():
            rule=options.get(rule_var.get())
            if not rule: return
            rid=rule["id"]; scenario=scenario_var.get(); vals={k:v.get().strip() for k,v in vars_by_name.items()}
            def num(key,default=1):
                try: n=int(vals.get(key,""))
                except Exception: raise ValueError("فیلد عددی را با عدد صحیح وارد کن.")
                if n<default: raise ValueError("مقدار واردشده معتبر نیست.")
                return n
            level=None; repeat=1
            try:
                if "level" in vals:
                    level=num("level",1)
                    rc=vals.get("respect_current","").strip(); rr=vals.get("respect_required","").strip()
                    if bool(rc) != bool(rr): raise ValueError("برای محاسبه سطح واقعی، هر دو مقدار Respect فعلی و موردنیاز را وارد کن یا هر دو را خالی بگذار.")
                    if rc and rr:
                        try: current_rp=int(rc); required_rp=int(rr)
                        except Exception: raise ValueError("مقادیر Respect باید عدد صحیح باشند.")
                        if current_rp<0 or required_rp<1: raise ValueError("مقادیر Respect معتبر نیستند.")
                        if current_rp>=required_rp: level += 1
                if "repeat" in vals: repeat=num("repeat",1)
            except ValueError as e: messagebox.showerror("ورودی نامعتبر",str(e),parent=self); return
            punishment=""; why=""; needs_review=False
            if rid=="rule_001": punishment="تعلیق کامل حساب کاربری"; why="قانون تجارت اکانت/اموال با ارز واقعی یا پیشنهاد آن، تعلیق کامل را تعیین کرده است."
            elif rid=="rule_002": punishment="محرومیت دائم حساب کاربری"; why="قانون انتقال، خرید یا فروش حساب، محرومیت دائم را تعیین کرده است."
            elif rid=="rule_003":
                punishment={1:"۱۴ روز محرومیت + ضبط اموال دزدیده‌شده",2:"۳۰ روز محرومیت + ضبط اموال دزدیده‌شده"}.get(repeat,"محرومیت دائم + ضبط اموال دزدیده‌شده")
                why="جدول تکرار قانون امنیت حساب: بار اول ۱۴ روز، بار دوم ۳۰ روز و بار سوم به بعد دائم."
            elif rid=="rule_004": punishment="۵ روز محرومیت برای اکانت اصلی + تعلیق اکانت استفاده‌شده برای رفرال"; why="مجازات صریح سوءاستفاده از رفرال خود در قانون چندین حساب."
            elif rid=="rule_005": punishment="مجازات ثابت و مستقلی در این بند تعیین نشده؛ در صورت ارتباط حساب با فرد محروم، بررسی و اعمال مجازات حساب‌های مرتبط طبق بندهای تخلف اصلی لازم است."; why="قانون اشتراک‌گذاری حساب، کاهش مجازات را مجاز نمی‌داند و در برخی تخلفات امکان محرومیت همه حساب‌های مرتبط را بیان می‌کند."; needs_review=True
            elif rid=="rule_006": punishment="مجازات مستقیم تعیین نشده؛ هشدار ریسک از دست دادن خانه و تجارت به دلیل فعالیت کمتر از ۲۰ ساعت در ماه."; why="متن قانون از ریسک از دست رفتن اموال می‌گوید و مجازات عددی یا مدت محرومیت تعیین نمی‌کند."; needs_review=True
            elif rid=="rule_007":
                if level is None: needs_review=True
                elif level<5: punishment="محرومیت دائم حساب کاربری"; why="سطح کمتر از ۵ طبق قانون مستقیماً محرومیت دائم دارد."
                else:
                    punishment="۳۰ روز محرومیت" if repeat==1 else "محرومیت دائم حساب کاربری"
                    if repeat>=4: punishment += " + محرومیت Hardware"
                    why="بار اول ۳۰ روز؛ تکرار، محرومیت دائم؛ از بار چهارم محرومیت Hardware نیز اضافه می‌شود."
                if scenario.endswith("آسیب به سرور"): punishment += "؛ احتمال محرومیت IP/HWID طبق بند ویژه"; needs_review=True
            elif rid=="rule_008": punishment="۳۰ روز محرومیت"; why="مجازات صریح استفاده از مود ایجادکننده برتری."
            elif rid=="rule_009":
                punishment="۳۰ روز محرومیت"
                if vals.get("faction")=="دسته ویژه/ملایم": punishment += " + اخراج از اقلیت مربوطه با ۸۰ FP"
                why="رد یا مختل کردن کنترل سیستم طبق متن قانون ۳۰ روز محرومیت دارد؛ برای اعضای دسته ویژه/ملایم، اخراج با ۸۰ FP نیز ذکر شده است."; needs_review=True
            elif rid=="rule_010":
                if scenario=="سوءاستفاده معمولی": punishment="ابتدا Kick و سپس Warn"; why="ترتیب مجازات صریح برای سوءاستفاده معمولی از باگ."
                else: punishment="ضبط تمامی دارایی‌ها + ۳۰ روز محرومیت؛ در موارد خسارت/سوءاستفاده شدید امکان محرومیت طولانی‌تر تا دائم"; why="بند ویژه کسب پول/سرقت اموال/خسارت، دامنه مجازات دارد و مقدار نهایی به میزان خسارت وابسته است."; needs_review=True
            elif rid=="rule_011":
                if level is not None and level<5: punishment="محرومیت دائم حساب کاربری"
                else: punishment="۱۴ روز محرومیت" if repeat==1 else "محرومیت دائم حساب کاربری"
                why="تبلیغات: ۱۴ روز در بار اول، تکرار دائم؛ سطح زیر ۵ مستقیماً دائم."
            elif rid=="rule_012":
                if level is not None and level<5: punishment="محرومیت دائم حساب کاربری"
                else: punishment={1:"۱۴ روز محرومیت",2:"۳۰ روز محرومیت"}.get(repeat,"محرومیت دائم حساب کاربری")
                why="کلاهبرداری با اموال: ۱۴ روز، بار دوم ۳۰ روز، بار سوم دائم؛ سطح زیر ۵ مستقیم دائم."
            elif rid=="rule_013":
                punishment="۳ روز محرومیت" if scenario=="کلاهبرداری در مسابقه" else "Warn"
                why="قانون برای کلاهبرداری غیرمالی Warn و برای کلاهبرداری در مسابقه ۳ روز محرومیت تعیین کرده است."
            elif rid=="rule_014":
                if level is None: needs_review=True
                else:
                    base=15 if level<=5 else 120 if level<=9 else 240 if level<=19 else 360 if level<=39 else 0
                    if base:
                        punishment=f"{base} دقیقه Mute"
                        if repeat==2: punishment += " + ۲ روز محرومیت از سرور بابت تکرار"
                        elif repeat>=3: punishment += f" + {5 + 2*(repeat-3)} روز محرومیت از سرور بابت تکرار"
                    else:
                        days=1 if repeat==1 else 2 if repeat==2 else 5 + 2*(repeat-3)
                        punishment=f"{days} روز محرومیت از سرور (سطح ۴۰+)"
                    why="مجازات پایه از جدول سطح واقعی گرفته شده؛ متن قانون برای تکرار +۲ روز ذکر می‌کند و مثال رسمی برای بار دوم ۲ روز و بار سوم ۵ روز نشان می‌دهد. از بار چهارم به بعد، نتیجه نیازمند تطبیق با سابقه پرونده است."
                    if repeat>=4: needs_review=True
            elif rid=="rule_015":
                if scenario=="فحاشی/آلودگی صوتی در مکان عمومی":
                    try: public_count=num("public_count",5)
                    except ValueError as e: messagebox.showerror("تعداد افراد",str(e),parent=self); return
                    if public_count<5:
                        messagebox.showerror("شرط مکان عمومی","برای این حالت باید حداقل ۵ نفر حاضر باشند. در غیر این صورت حالت مکان غیرعمومی را انتخاب کن.",parent=self); return
                if scenario=="فحاشی در مکان غیرعمومی": punishment="مجازات زبان طبق قانون مربوط به توهین"; needs_review=True; why="قانون صراحتاً به مجازات زبان ارجاع داده و جدول مجازات در همین بند نیست."
                elif scenario=="فحاشی/آلودگی صوتی در مکان عمومی":
                    punishment={1:"۵۰۰ دقیقه Mute",2:"۵ روز محرومیت از سرور",3:"۲۰ روز محرومیت از سرور"}.get(repeat,"محرومیت استفاده از میکروفون برای همیشه")
                    why="جدول تخلف میکروفون در مکان عمومی: بار اول ۵۰۰ دقیقه، دوم ۵ روز، سوم ۲۰ روز، چهارم به بعد محرومیت دائمی میکروفون."
                else:
                    punishment={1:"۲۰۰ دقیقه Mute",2:"۳۵۰ دقیقه Mute",3:"۵۰۰ دقیقه Mute",4:"Warn"}.get(repeat,"محرومیت استفاده از میکروفون برای همیشه")
                    why="جدول پخش موسیقی با میکروفون: ۲۰۰/۳۵۰/۵۰۰ دقیقه، بار چهارم Warn و تکرار پس از بار پنجم محرومیت دائمی میکروفون." 
            elif rid=="rule_016":
                sev=vals.get("severity","کم")
                base="۱۲۰ دقیقه Mute" if sev=="کم" else "۳ روز محرومیت"
                if repeat>1: base += f" + {3*(repeat-1)} روز محرومیت اضافی بابت تکرار"
                punishment=base; why="شدت کم: ۱۲۰ دقیقه Mute؛ شدت زیاد: ۳ روز؛ در هر تکرار ۳ روز اضافه می‌شود."
            elif rid=="rule_017": punishment="۶۰ دقیقه Mute"; why="مجازات صریح تمسخر/توهین کم‌شدت به لیدر یا هلپر."
            elif rid=="rule_018": punishment="۱۵ دقیقه Mute"; why="مجازات صریح اسپم."
            elif rid in ("rule_019","rule_020"):
                if level is None: needs_review=True
                else:
                    bands=[(1,5),(6,9),(10,19),(20,39),(40,999)]
                    table=[15,30,60,120,240] if rid=="rule_019" else [30,60,120,240,360]
                    minutes=next((table[i] for i,(lo,hi) in enumerate(bands) if lo<=level<=hi),None)
                    punishment=f"{minutes} دقیقه AJail" if minutes else "سطح نامعتبر"
                    why="محاسبه بر اساس بازه سطح واقعی و جدول رسمی همین قانون."
            elif rid=="rule_021": punishment="Kick یا توقف مسابقه/مصاحبه"; why="مجازات پایه صریح است؛ مجازات شدیدتر فقط با اجازه مدیران/سرپرست مجاز است."
            elif rid=="rule_022":
                punishment="محرومیت دائم" if vals.get("refused")=="بله" or scenario=="رد تغییر نام توسط بازیکن" else ("تغییر نام کلن" if scenario=="نام نامناسب کلن" else "تغییر نام کاربری")
                why="ابتدا تغییر نام؛ در صورت عدم امکان یا رد بازیکن، محرومیت دائم."
            elif rid=="rule_023":
                punishment="Warn" if repeat>1 else "Kick" if scenario=="درخواست شخصی با report" else "۳۰ دقیقه Mute"
                why="استفاده نامرتبط: ۳۰ دقیقه Mute؛ درخواست شخصی: Kick؛ در صورت تکرار Warn."
            elif rid=="rule_024":
                if scenario=="استفاده نامرتبط از newbie": punishment="۳۰ دقیقه Mute"; why="مجازات صریح استفاده نامرتبط از دستور newbie."
                else:
                    sev="زیاد"; punishment="۳ روز محرومیت" if repeat==1 else f"{3 + 3*(repeat-1)} روز محرومیت"
                    why="توهین شدید در گفتگوی newbie طبق قانون، مشابه توهین به ادمین‌ها محاسبه می‌شود: ۳ روز پایه و ۳ روز اضافه در هر تکرار."
            elif rid=="rule_025": punishment="۱۴ روز محرومیت" if repeat==1 else "محرومیت دائم"; why="درخواست آزاردهنده/دارای زبان نامناسب: ۱۴ روز؛ تکرار دائم."
            elif rid=="rule_026":
                mapping={"مزاحمت در رانندگی":"۵ ساعت Suspend Driver License","مزاحمت عمومی":"۶۰ دقیقه AJail","درخواست شخصی از ادمین در حال وظیفه":"Kick" if repeat==1 else "Warn","مزاحمت با وسیله نقلیه":"Kick" if repeat==1 else "Warn" if repeat==2 else "مصادره دائمی وسیله نقلیه","سایر مورد دارای مجازات ۷ روزه":"۷ روز محرومیت"}
                punishment=mapping[scenario]; why="مجازات از بند متناظر قانون مزاحمت استخراج شده است؛ در موارد دارای توالی، شماره تکرار مسیر مجازات را تعیین می‌کند."
                if scenario in ("مزاحمت با وسیله نقلیه",): needs_review=True
            elif rid=="rule_027":
                mapping={"استفاده بی‌دلیل از stopevent":"Kick","اخلال در مسابقه":"Warn" if repeat==1 else "۳ روز محرومیت","فیلم‌برداری نکردن شرکت‌کننده/برگزارکننده":"۷ روز محرومیت","سوءاستفاده از دستورات Event":"۳ روز محرومیت","نداشتن مدرک پرداخت جایزه":"Warn","ناداوری/انتخاب زودهنگام برنده":"۳ روز محرومیت","تخلف دارای توالی Kick/Warn/7 روز":"Kick" if repeat==1 else "Warn" if repeat==2 else "۷ روز محرومیت"}
                punishment=mapping[scenario]; why="مجازات از بند مشخص مسابقات استخراج شده؛ در مورد فیلم‌برداری، استثنای لانچر/AG:SAMP باید بررسی شود."
                if scenario in ("فیلم‌برداری نکردن شرکت‌کننده/برگزارکننده","تخلف دارای توالی Kick/Warn/7 روز"): needs_review=True
            elif rid=="rule_028": punishment="حذف Boombox و Kick؛ در تکرار Warn" if repeat==1 else "Warn"; why="ترتیب مجازات Boombox طبق متن قانون."
            elif rid=="rule_029":
                if scenario=="جعل مدرک":
                    if level is None: needs_review=True
                    elif level<5: punishment="محرومیت دائم حساب کاربری"
                    else: punishment="۳۰ روز محرومیت" if repeat==1 else "محرومیت دائم حساب کاربری"
                    if repeat>=4 and level is not None and level>=5: punishment += " + محرومیت Hardware"
                    why="قانون جعل مدارک مجازات Cheats را ارجاع می‌دهد؛ بنابراین سطح زیر ۵ مستقیم دائم، بار اول ۳۰ روز، تکرار دائم و از بار چهارم Hardware نیز اضافه می‌شود."
                elif scenario=="شکایت بی‌مورد": punishment="۵ تا ۳۰ روز محرومیت"; why="قانون بازه ۵ تا ۳۰ روز را مشخص کرده اما فرمول انتخاب روز دقیق ندارد."; needs_review=True
                else:
                    try:
                        if not vals.get("age","").strip(): raise ValueError("سن مدرک را به روز وارد کن.")
                        age=num("age",0)
                    except ValueError as e: messagebox.showerror("سن مدرک",str(e),parent=self); return
                    invalid_source=vals.get("source")=="شخص دیگر" and vals.get("exception")!="بله"
                    punishment="رد خودکار شکایت به دلیل نامعتبر بودن مدرک" if age>7 or invalid_source else "مدرک از نظر مهلت و منبع اولیه معتبر است؛ محتوای آن باید بررسی شود"
                    why="مدارک حداکثر ۷ روز اعتبار دارند و باید توسط شاکی تهیه شده باشند؛ استثناهای تقلب، تجارت غیرقانونی و مود غیرمجاز لحاظ شده‌اند."
            elif rid=="rule_030": punishment="قابل محاسبه نیست؛ متن این بند در فایل منبع خالی است. از بندهای دیگر مسابقات استفاده کن و این مورد باید با نسخه کامل قوانین تطبیق داده شود."; why="در فایل منبع، عنوان این بند تکراری است اما متن قانون و مجازات ندارد."; needs_review=True
            elif rid=="rule_031": punishment="Warn"; why="مجازات صریح تهدید یا باج‌گیری."
            elif rid=="rule_032": punishment="درخواست شکایت فقط تا ۷ روز پس از اعمال مجازات قابل ثبت است؛ خارج از مهلت، شکایت به‌صورت خودکار رد می‌شود."; why="مهلت شکایت از اعضای تیم کارکنان در متن قانون ۷ روز تعیین شده است؛ این بند مجازات جدیدی برای کارمند تعیین نمی‌کند."
            if not punishment: needs_review=True; punishment="نتیجه قطعی قابل محاسبه نیست؛ ارجاع به مدیر"; why="در متن این حالت فرمول یا مجازات قطعی مشخص نشده است."
            if needs_review: punishment += "\n⚠ بررسی تکمیلی لازم است؛ نتیجه بالا پیشنهاد مبتنی بر بند صریح است، نه تصمیم نهایی."
            current_result.update(punishment=punishment,reason=why,rule=rule,level=level or "",repeat=repeat)
            result.config(text=f"نتیجه محاسبه برای: {rule['title']}\nنوع تخلف: {scenario}\nسطح واقعی محاسبه‌شده: {level if level is not None else '—'}\n\nمجازات پیشنهادی: {punishment}\n\nمبنای محاسبه: {why}\n\nمسئولیت تأیید نهایی با ادمین است؛ برنامه مجازات را روی سرور اعمال نمی‌کند.")

        disclaimer=tk.Frame(inner,bg="#2b1b1b",padx=10,pady=7); disclaimer.pack(fill="x",pady=(0,8))
        self.label(disclaimer,"این ابزار بر اساس متن قوانین بارگذاری‌شده پیشنهاد محاسباتی ارائه می‌دهد. در مواردی که متن قانون بازه، استثنا یا اختیار مدیریتی دارد، هشدار بررسی تکمیلی نمایش داده می‌شود. هیچ مجازاتی خودکار روی سرور اعمال نمی‌شود.",8,WARNING,wraplength=950,justify="right").pack(anchor="e")
        actions=tk.Frame(inner,bg=BG); actions.pack(fill="x",pady=5)
        self.button(actions,"محاسبه مجازات",calculate,True).pack(side="right",padx=4)
        accepted=tk.BooleanVar(value=False)
        tk.Checkbutton(actions,text="نتیجه را بررسی کردم و به‌عنوان ادمین مسئول ثبت آن هستم.",variable=accepted,bg=BG,fg=TEXT,selectcolor=PANEL,activebackground=BG,activeforeground=TEXT,font=("Segoe UI",9)).pack(side="right",padx=8)
        def save_result():
            rule=current_result.get("rule")
            if not rule or not current_result.get("punishment"):
                messagebox.showwarning("ابتدا محاسبه کن","ابتدا قانون و اطلاعات را وارد و محاسبه مجازات را اجرا کن.",parent=self); return
            if not admin.get().strip(): messagebox.showwarning("نام ادمین","نام ادمین را وارد کن.",parent=self); return
            if not accepted.get(): messagebox.showwarning("تأیید مسئولیت","برای ثبت نتیجه، تأیید مسئولیت لازم است.",parent=self); return
            try:
                with db() as con:
                    cur=con.execute("""INSERT INTO manual_decisions
                    (created_at,admin_name,player_name,player_id,rule_id,rule_title,player_level,repeat_count,punishment,reasoning,disclaimer_accepted)
                    VALUES(?,?,?,?,?,?,?,?,?,?,1)""",(now_text(),admin.get().strip(),player.get().strip(),pid.get().strip(),rule["id"],rule["title"],str(current_result.get("level","")),str(current_result.get("repeat","")),current_result["punishment"],current_result["reason"]))
                    did=cur.lastrowid
                log_action("ثبت نتیجه محاسبه مجازات","manual_decision",did,f"{admin.get()} / {player.get()} / {rule['title']} / {current_result['punishment']}")
                messagebox.showinfo("ثبت شد",f"نتیجه محاسبه با شناسه {did} ذخیره شد.",parent=self)
                accepted.set(False)
            except Exception as exc: messagebox.showerror("خطا در ذخیره",str(exc),parent=self)
        self.button(actions,"ثبت نتیجه محاسبه‌شده",save_result).pack(side="right",padx=4)
        self.label(inner,"تاریخچه آخرین نتایج محاسبه‌شده",9,TEXT,True).pack(anchor="e",pady=(10,4))
        hist=self.tree(inner,("id","date","admin","player","rule","punishment"),("شناسه","زمان","ادمین","بازیکن","قانون","نتیجه"),(45,125,90,100,220,260))
        with db() as con:
            rows=con.execute("SELECT id,created_at,admin_name,player_name,rule_title,punishment FROM manual_decisions ORDER BY id DESC LIMIT 30").fetchall()
        for r in rows: hist.insert("","end",values=(r["id"],r["created_at"],r["admin_name"],r["player_name"] or "—",r["rule_title"],r["punishment"]))
        self.label(inner,"توجه: سطح باید سطح واقعی بازیکن بر اساس Respect Points باشد. در صورت رسیدن RP به حد نصاب BuyLevel، سطح را مطابق قانون اصلاح کن.",8,MUTED,wraplength=950).pack(anchor="e",pady=6)


    def show_cases(self):
        self.current_page="cases"; self.clear()
        self.heading("مدیریت پرونده‌ها","ثبت، پیگیری، ویرایش و نگهداری لینک شکایت و وضعیت رسیدگی")
        bar=tk.Frame(self.content,bg=PANEL,padx=10,pady=10); bar.pack(fill="x",pady=(0,10))
        q=tk.StringVar(); self.label(bar,"جست‌وجو",8,MUTED).pack(anchor="e"); self.entry(bar,q).pack(fill="x",pady=4)
        filt=tk.StringVar(value="همه وضعیت‌ها")
        filt_box=ttk.Combobox(bar,textvariable=filt,values=["همه وضعیت‌ها","در انتظار بررسی","در حال بررسی","تأیید شد","رد شد","مختومه"],state="readonly",justify="right")
        filt_box.pack(fill="x",pady=4)
        actions=tk.Frame(bar,bg=PANEL); actions.pack(fill="x")
        self.button(actions,"پرونده جدید",self.case_dialog,True).pack(side="right",padx=3)
        t=self.tree(self.content,("id","player","violation","level","repeat","status","date"),("شماره","بازیکن","نوع تخلف","سطح","تکرار","وضعیت","تاریخ"),(65,150,230,65,65,125,145))
        def refresh(*_):
            t.delete(*t.get_children()); query=q.get().strip()
            sql="SELECT * FROM cases WHERE (player LIKE ? OR violation LIKE ? OR COALESCE(player_id,'') LIKE ?)"
            args=[f"%{query}%"]*3
            if filt.get()!="همه وضعیت‌ها": sql+=" AND status=?"; args.append(filt.get())
            sql+=" ORDER BY id DESC"
            with db() as con: rows=con.execute(sql,args).fetchall()
            for r in rows: t.insert("","end",iid=str(r['id']),values=(r['id'],r['player'],r['violation'],r['real_level'] or r['level'] or "—",r['repeat_count'] or 1,r['status'],r['created_at']))
        def selected():
            s=t.selection(); return int(s[0]) if s else None
        def edit():
            cid=selected()
            if cid is None: messagebox.showwarning("انتخاب پرونده","یک پرونده را انتخاب کن."); return
            with db() as con: r=con.execute("SELECT * FROM cases WHERE id=?",(cid,)).fetchone()
            self.case_dialog(r,refresh)
        def details():
            cid=selected()
            if cid is None: return
            with db() as con: r=con.execute("SELECT * FROM cases WHERE id=?",(cid,)).fetchone()
            d=tk.Toplevel(self); d.title(f"پرونده {cid}"); d.geometry("620x570"); d.configure(bg=BG)
            self.label(d,f"پرونده شماره {cid}",15,ACCENT,True).pack(anchor="e",padx=18,pady=14)
            info=(f"بازیکن: {r['player']}\nPlayer ID: {r['player_id'] or '—'}\nتخلف: {r['violation']}\nسطح: {r['real_level'] or r['level'] or '—'}\nتکرار ثبت‌شده: {r['repeat_count'] or 1}\nوضعیت: {r['status']}\nادمین: {r['admin_name'] or '—'}\nتاریخ: {r['created_at']}\nلینک شکایت: {r['complaint_url'] or '—'}\nنتیجه: {r['outcome'] or '—'}\n\nتوضیحات:\n{r['details'] or '—'}")
            box=tk.Text(d,bg=PANEL,fg=TEXT,wrap="word",relief="flat",font=("Segoe UI",10),padx=14,pady=14); box.pack(fill="both",expand=True,padx=16,pady=8); box.insert("1.0",info); box.configure(state="disabled")
            if r['complaint_url']:
                self.button(d,"باز کردن لینک شکایت",lambda:webbrowser.open(r['complaint_url']),True).pack(anchor="e",padx=16,pady=10)
        def delete():
            cid=selected()
            if cid and messagebox.askyesno("حذف پرونده",f"پرونده {cid} حذف شود؟"):
                with db() as con: con.execute("DELETE FROM cases WHERE id=?",(cid,))
                log_action("حذف پرونده","case",cid); refresh()
        self.button(actions,"جزئیات",details).pack(side="right",padx=3)
        self.button(actions,"ویرایش",edit).pack(side="right",padx=3)
        self.button(actions,"حذف",delete).pack(side="right",padx=3)
        self.button(actions,"تازه‌سازی",refresh).pack(side="left",padx=3)
        q.trace_add("write",refresh); filt_box.bind("<<ComboboxSelected>>",refresh); t.bind("<Double-1>",lambda e:details()); refresh()

    def case_dialog(self, record=None, on_saved=None):
        d=tk.Toplevel(self); d.title("ثبت پرونده" if not record else "ویرایش پرونده"); d.geometry("620x760"); d.configure(bg=BG); d.transient(self); d.grab_set()
        self.label(d,"اطلاعات پرونده",16,TEXT,True).pack(anchor="e",padx=20,pady=(16,8))
        with db() as con:
            player_rows = con.execute("SELECT id,username,server_id FROM players ORDER BY username COLLATE NOCASE").fetchall()
        player_options = {f"{r['id']} | {r['username']} ({r['server_id'] or 'بدون ID'})": r for r in player_rows}
        linked_var = tk.StringVar(value="")
        if record and record['player_ref']:
            for label, row in player_options.items():
                if row['id'] == record['player_ref']:
                    linked_var.set(label)
                    break
        self.label(d,"اتصال اختیاری به پروفایل ثبت‌شده",8,MUTED).pack(anchor="e",padx=22,pady=(3,1))
        linked_box = ttk.Combobox(d,textvariable=linked_var,values=list(player_options),state="readonly",justify="right")
        linked_box.pack(fill="x",padx=22,pady=(0,5))
        fields={}
        defaults={'player':record['player'] if record else '', 'player_id':record['player_id'] if record else '',
                  'violation':record['violation'] if record else '', 'level':record['level'] if record else '',
                  'real_level':record['real_level'] if record else '', 'repeat_count':record['repeat_count'] if record else 1,
                  'status':record['status'] if record else 'در انتظار بررسی','complaint_url':record['complaint_url'] if record else '',
                  'admin_name':record['admin_name'] if record else self.get_setting('admin_name'), 'outcome':record['outcome'] if record else ''}
        for key,title in [('player','نام بازیکن'),('player_id','Player ID'),('violation','عنوان تخلف'),('level','Level نمایشی'),('real_level','سطح واقعی'),('repeat_count','شماره تکرار تخلف'),('complaint_url','لینک شکایت'),('admin_name','نام ادمین'),('outcome','نتیجه رسیدگی')]:
            self.label(d,title,8,MUTED).pack(anchor="e",padx=22,pady=(6,1)); v=tk.StringVar(value='' if defaults[key] is None else str(defaults[key])); fields[key]=v; self.entry(d,v).pack(fill="x",padx=22,ipady=6)
        def fill_from_profile(_=None):
            selected_profile = player_options.get(linked_var.get())
            if selected_profile:
                fields['player'].set(selected_profile['username'])
                fields['player_id'].set(selected_profile['server_id'] or '')
        linked_box.bind('<<ComboboxSelected>>', fill_from_profile)
        self.label(d,"وضعیت",8,MUTED).pack(anchor="e",padx=22,pady=(6,1))
        status=tk.StringVar(value=defaults['status']); fields['status']=status
        ttk.Combobox(d,textvariable=status,values=["در انتظار بررسی","در حال بررسی","تأیید شد","رد شد","مختومه"],state="readonly",justify="right").pack(fill="x",padx=22)
        self.label(d,"توضیحات / شرح اتفاق",8,MUTED).pack(anchor="e",padx=22,pady=(7,2))
        details=tk.Text(d,height=5,bg=PANEL2,fg=TEXT,insertbackground=TEXT,relief="flat",wrap="word"); details.pack(fill="x",padx=22)
        if record and record['details']: details.insert("1.0",record['details'])
        checklist=self.rules_data.get('evidence_checklist',[])
        self.label(d,"بررسی مدارک (ذخیره همراه پرونده)",8,MUTED).pack(anchor="e",padx=22,pady=(7,2))
        old=[]
        if record:
            try: old=json.loads(record['evidence_json'] or '[]')
            except Exception: old=[]
        vars=[]
        for item in checklist:
            v=tk.BooleanVar(value=item in old); vars.append((item,v))
            tk.Checkbutton(d,text=item,variable=v,bg=BG,fg=TEXT,activebackground=BG,activeforeground=TEXT,selectcolor=PANEL2,anchor="e",justify="right",font=("Segoe UI",8)).pack(fill="x",padx=22)
        def save():
            player=fields['player'].get().strip(); violation=fields['violation'].get().strip()
            if not player or not violation: messagebox.showerror("ورودی ناقص","نام بازیکن و عنوان تخلف الزامی است.",parent=d); return
            url=fields['complaint_url'].get().strip()
            if url and not url.startswith(('http://','https://')): messagebox.showerror("لینک نامعتبر","لینک باید با http:// یا https:// شروع شود.",parent=d); return
            try:
                level=int(fields['level'].get()) if fields['level'].get().strip() else None
                real=int(fields['real_level'].get()) if fields['real_level'].get().strip() else None
                repeat=int(fields['repeat_count'].get())
                if repeat<1 or (level is not None and level<1) or (real is not None and real<1): raise ValueError
            except ValueError: messagebox.showerror("ورودی نامعتبر","Level و شماره تکرار باید عدد معتبر باشند.",parent=d); return
            ev=json.dumps([item for item,v in vars if v.get()],ensure_ascii=False)
            linked_profile = player_options.get(linked_var.get())
            player_ref = linked_profile['id'] if linked_profile else None
            with db() as con:
                if record:
                    con.execute("UPDATE cases SET player=?,player_id=?,violation=?,level=?,details=?,status=?,complaint_url=?,player_ref=?,repeat_count=?,real_level=?,outcome=?,admin_name=?,evidence_json=?,updated_at=? WHERE id=?",
                                (player,fields['player_id'].get().strip(),violation,level,details.get('1.0','end').strip(),fields['status'].get(),url,player_ref,repeat,real,fields['outcome'].get().strip(),fields['admin_name'].get().strip(),ev,now_text(),record['id']))
                    cid=record['id']; action="ویرایش پرونده"
                else:
                    cur=con.execute("INSERT INTO cases(player,player_id,violation,level,details,status,created_at,complaint_url,player_ref,repeat_count,real_level,outcome,admin_name,evidence_json,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                                    (player,fields['player_id'].get().strip(),violation,level,details.get('1.0','end').strip(),fields['status'].get(),now_text(),url,player_ref,repeat,real,fields['outcome'].get().strip(),fields['admin_name'].get().strip(),ev,now_text()))
                    cid=cur.lastrowid; action="ثبت پرونده جدید"
            log_action(action,"case",cid,player+" / "+violation); d.destroy()
            if on_saved: on_saved()
            elif self.current_page=="cases": self.show_cases()
        self.button(d,"ذخیره پرونده",save,True).pack(anchor="e",padx=22,pady=14)

    def show_evidence(self):
        self.current_page="evidence"; self.clear()
        self.heading("چک‌لیست بررسی مدارک","این موارد از بخش شکایات متن قوانین استخراج شده‌اند؛ بررسی انسانی و استثناها همچنان ضروری است.")
        for item in self.rules_data.get('evidence_checklist',[]):
            row=tk.Frame(self.content,bg=PANEL,padx=14,pady=11); row.pack(fill="x",pady=3)
            tk.Label(row,text=item,bg=PANEL,fg=TEXT,font=("Segoe UI",9),anchor="e",justify="right").pack(fill="x")
        note=tk.Frame(self.content,bg="#2b261b",padx=14,pady=12); note.pack(fill="x",pady=12)
        self.label(note,"تیک‌زدن چک‌لیست به معنی تأیید قطعی اصالت مدرک نیست. استثناهای هر بند باید با متن کامل قانون تطبیق داده شوند.",9,WARNING).pack(anchor="e")
        self.button(self.content,"ثبت پرونده همراه چک‌لیست",self.case_dialog,True).pack(anchor="e",pady=5)

    def show_logs(self):
        self.current_page="logs"; self.clear(); self.heading("تاریخچه اقدامات","ثبت محلی عملیات مهم مانند ایجاد، ویرایش و حذف پرونده‌ها و پروفایل‌ها")
        bar=tk.Frame(self.content,bg=PANEL,padx=10,pady=8); bar.pack(fill="x",pady=(0,8))
        q=tk.StringVar(); self.entry(bar,q).pack(fill="x")
        t=self.tree(self.content,("id","date","action","type","entity","details"),("ID","زمان","اقدام","بخش","شناسه","جزئیات"),(55,155,160,90,65,350))
        def refresh(*_):
            t.delete(*t.get_children())
            with db() as con: rows=con.execute("SELECT * FROM action_logs WHERE action LIKE ? OR details LIKE ? ORDER BY id DESC LIMIT 1000",(f"%{q.get()}%",f"%{q.get()}%")).fetchall()
            for r in rows: t.insert("","end",values=(r['id'],r['created_at'],r['action'],r['entity_type'],r['entity_id'] or "—",r['details'] or ""))
        q.trace_add("write",refresh); refresh()

    def show_reports(self):
        self.current_page="reports"; self.clear(); self.heading("گزارش‌ها و آمار","خلاصه وضعیت پرونده‌ها و فعالیت‌ها؛ داده‌ها از دیتابیس محلی خوانده می‌شوند.")
        with db() as con:
            total=con.execute("SELECT COUNT(*) FROM cases").fetchone()[0]
            statuses=con.execute("SELECT status,COUNT(*) c FROM cases GROUP BY status ORDER BY c DESC").fetchall()
            violations=con.execute("SELECT violation,COUNT(*) c FROM cases GROUP BY violation ORDER BY c DESC LIMIT 8").fetchall()
            pc=con.execute("SELECT COUNT(*) FROM players").fetchone()[0]
            actions=con.execute("SELECT COUNT(*) FROM action_logs").fetchone()[0]
        cards=tk.Frame(self.content,bg=BG); cards.pack(fill="x")
        for title,val in [("کل پرونده‌ها",total),("پروفایل بازیکنان",pc),("اقدامات ثبت‌شده",actions)]: self.card(cards,title,val).pack(side="left",fill="both",expand=True,padx=5)
        area=tk.Frame(self.content,bg=PANEL,padx=18,pady=14); area.pack(fill="both",expand=True,pady=14)
        self.label(area,"توزیع وضعیت پرونده‌ها",12,TEXT,True).pack(anchor="e",pady=6)
        if not statuses: self.label(area,"هنوز داده‌ای برای گزارش وجود ندارد.",9,MUTED).pack(anchor="e")
        for r in statuses:
            line=tk.Frame(area,bg=PANEL); line.pack(fill="x",pady=5)
            self.label(line,r['status'],9,TEXT).pack(side="right")
            self.label(line,str(r['c']),9,ACCENT,True).pack(side="left")
        self.label(area,"بیشترین عناوین تخلف ثبت‌شده",11,TEXT,True).pack(anchor="e",pady=(16,5))
        for r in violations: self.label(area,f"{r['violation']}  —  {r['c']} پرونده",9,MUTED).pack(anchor="e",pady=2)
        self.button(self.content,"خروجی CSV پرونده‌ها",self.export_cases,True).pack(anchor="e")

    def export_cases(self):
        path=filedialog.asksaveasfilename(defaultextension=".csv",filetypes=[("CSV","*.csv")],initialfile="arsacia_cases.csv")
        if not path: return
        import csv
        with db() as con: rows=con.execute("SELECT id,player,player_id,violation,level,real_level,repeat_count,status,created_at,complaint_url,details FROM cases ORDER BY id").fetchall()
        with open(path,"w",newline="",encoding="utf-8-sig") as f:
            w=csv.writer(f); w.writerow(rows[0].keys() if rows else ["id","player","player_id","violation","level","real_level","repeat_count","status","created_at","complaint_url","details"])
            for r in rows: w.writerow(tuple(r))
        log_action("خروجی CSV پرونده‌ها","report",None,path); messagebox.showinfo("انجام شد","فایل CSV ذخیره شد.")

    def show_backup(self):
        self.current_page="backup"; self.clear(); self.heading("پشتیبان‌گیری و بازیابی","از دیتابیس محلی نسخه پشتیبان بگیر یا یک نسخه قبلی را بازیابی کن.")
        box=tk.Frame(self.content,bg=PANEL,padx=20,pady=20); box.pack(fill="x",pady=10)
        self.label(box,"ساخت نسخه پشتیبان",13,TEXT,True).pack(anchor="e")
        self.label(box,"یک فایل مستقل از دیتابیس SQLite ذخیره می‌شود. بهتر است قبل از هر بروزرسانی نسخه پشتیبان بگیری.",9,MUTED).pack(anchor="e",pady=6)
        def backup():
            path=filedialog.asksaveasfilename(defaultextension=".db",filetypes=[("SQLite database","*.db")],initialfile=f"arsacia_backup_{datetime.now():%Y%m%d_%H%M}.db")
            if not path:return
            try:
                with db() as src, sqlite3.connect(path) as dst: src.backup(dst)
                log_action("ایجاد نسخه پشتیبان","backup",None,path); messagebox.showinfo("پشتیبان ساخته شد","نسخه پشتیبان با موفقیت ذخیره شد.")
            except Exception as e: messagebox.showerror("خطا",str(e))
        self.button(box,"ساخت نسخه پشتیبان",backup,True).pack(anchor="e",pady=8)
        restore=tk.Frame(self.content,bg=PANEL,padx=20,pady=20); restore.pack(fill="x",pady=10)
        self.label(restore,"بازیابی نسخه پشتیبان",13,TEXT,True).pack(anchor="e")
        self.label(restore,"هشدار: بازیابی، اطلاعات فعلی دیتابیس را با نسخه انتخاب‌شده جایگزین می‌کند. قبلش حتماً بکاپ بگیر.",9,WARNING).pack(anchor="e",pady=6)
        def do_restore():
            path=filedialog.askopenfilename(filetypes=[("SQLite database","*.db"),("All files","*.*")])
            if not path:return
            if not messagebox.askyesno("تأیید بازیابی","اطلاعات فعلی جایگزین شود؟ ابتدا از دیتابیس فعلی نسخه پشتیبان گرفته شود؟"):return
            try:
                with sqlite3.connect(path) as test:
                    integrity=test.execute("PRAGMA integrity_check").fetchone()[0]
                    tables={x[0] for x in test.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                if integrity!="ok" or 'cases' not in tables: raise ValueError("فایل انتخاب‌شده دیتابیس معتبر این برنامه نیست.")
                stamp=datetime.now().strftime('%Y%m%d_%H%M%S'); shutil.copy2(DB_PATH,DATA_DIR/f"pre_restore_{stamp}.db")
                shutil.copy2(path,DB_PATH); init_db(); log_action("بازیابی نسخه پشتیبان","backup",None,path)
                messagebox.showinfo("بازیابی شد","دیتابیس بازیابی شد. برنامه را یک‌بار ببند و دوباره اجرا کن.")
            except Exception as e: messagebox.showerror("خطا در بازیابی",str(e))
        self.button(restore,"انتخاب فایل و بازیابی",do_restore).pack(anchor="e",pady=8)

    def show_settings(self):
        self.current_page="settings"; self.clear(); self.heading("تنظیمات و راهنمای برنامه","نسخه ۱.۰.۱ — ابزار شخصی ادمین، آفلاین و بدون اتصال به UCP")
        box=tk.Frame(self.content,bg=PANEL,padx=18,pady=18); box.pack(fill="x",pady=8)
        self.label(box,"تنظیمات",13,TEXT,True).pack(anchor="e")
        self.label(box,"نام ادمین (برای ثبت در پرونده‌ها)",9,MUTED).pack(anchor="e",pady=(12,3))
        name=tk.StringVar(value=self.get_setting('admin_name'))
        self.entry(box,name).pack(fill="x",ipady=7)
        def save(): self.set_setting('admin_name',name.get().strip()); messagebox.showinfo("ذخیره شد","تنظیمات ذخیره شدند.")
        self.button(box,"ذخیره تنظیمات",save,True).pack(anchor="e",pady=10)
        guide=tk.Frame(self.content,bg=PANEL,padx=18,pady=18); guide.pack(fill="both",expand=True,pady=8)
        self.label(guide,"راهنمای سریع",13,TEXT,True).pack(anchor="e",pady=(0,8))
        text=("۱. داشبورد: آمار کلی و دسترسی سریع.\n\n"
              "۲. پروفایل بازیکنان: اطلاعات بازیکنان را به‌صورت محلی ثبت و ویرایش کن. این بخش به UCP متصل نیست.\n\n"
              "۳. بانک قوانین: متن بندهای استخراج‌شده از فایل قوانین ارسالی را جست‌وجو کن. متن منبع اصلی نیز در data/official_rules_source.md نگهداری می‌شود.\n\n"
              "۴. محاسبه مجازات: جدول‌های سطحی Non-RP و Kamikaze محاسبه می‌شوند. در «مساعد محاسبه قوانین»، برای هر قانون مسیر و فیلدهای متناسب با همان تخلف نمایش داده می‌شود و مجازات بر اساس بندهای صریح قوانین پیشنهاد می‌شود. موارد مبهم با هشدار بررسی تکمیلی مشخص می‌شوند؛ برنامه از ادمین نمی‌خواهد مجازات را از خودش وارد کند.\n\n"
              "۵. پرونده‌ها: نام بازیکن، نوع تخلف، سطح، تکرار، لینک شکایت، توضیحات، وضعیت و چک‌لیست مدارک را ذخیره کن.\n\n"
              "۶. تاریخچه: عملیات مهم در دیتابیس ثبت می‌شوند.\n\n"
              "۷. گزارش‌ها: آمار پرونده‌ها و خروجی CSV.\n\n"
              "۸. پشتیبان‌گیری: قبل از بروزرسانی یا جابجایی، از دیتابیس نسخه پشتیبان بگیر.\n\n"
              "محدودیت‌ها: برنامه مستقل و آفلاین است؛ اتصال UCP، دریافت خودکار اطلاعات بازیکن، تأیید اصالت مدرک و اعمال خودکار مجازات ندارد. متن قوانین بر اساس فایل ارسال‌شده تهیه شده و به‌روز بودن آن باید توسط مدیریت تأیید شود.")
        t=tk.Text(guide,bg="#101010",fg=TEXT,wrap="word",relief="flat",font=("Segoe UI",9),padx=12,pady=12); t.pack(fill="both",expand=True); t.insert("1.0",text); t.configure(state="disabled")


if __name__ == "__main__":
    init_db()
    app = AdminDesk()
    app.mainloop()
