"""
毕方键鼠大师
键鼠录制播放自动化工具

版本：v2.1
作者：INTP观察室
"""

import tkinter as tk
from tkinter import ttk, messagebox, simpledialog, filedialog
import time
import threading
import json
import os
import hashlib
import base64
import platform
import webbrowser
from pynput import mouse, keyboard
from pynput.mouse import Button
from pynput.keyboard import Key, Listener as KeyboardListener
from queue import Queue

# ==============================================
# 🔧 只需要改这一个变量！
# ==============================================
IS_DEBUG = False  # True=开发模式(跳过授权) | False=发布模式(需要授权)
# ==============================================

# 颜色配置
COLORS = {
    "bg": "#F5F7FA",
    "card": "#FFFFFF",
    "border": "#E4E7EB",
    "text": "#1F2937",
    "text_light": "#6B7280",
    "brand": "#5A7A95",
    "brand_hover": "#6C8AAB",
    "success": "#10B981",
    "warning": "#F59E0B",
    "error": "#EF4444"
}

# 最大事件数限制
MAX_EVENTS = 50000


class RoundedButton(tk.Canvas):
    """圆角按钮组件"""
    def __init__(self, parent, text="", command=None, bg_color=COLORS["brand"],
                 hover_color=COLORS["brand_hover"], text_color="white",
                 corner_radius=8, width=100, height=32, font=None):
        self.command = command
        self.bg_color = bg_color
        self.hover_color = hover_color
        self.current_color = bg_color
        self.corner_radius = corner_radius
        self.text = text
        self.width = width
        self.height = height
        
        super().__init__(parent, width=width, height=height, 
                        highlightthickness=0, cursor="hand2",
                        bg=parent.cget("bg") if parent else COLORS["bg"])
        
        self.font = font or ("Microsoft YaHei", 9)
        
        self.draw_button()
        self.bind("<Button-1>", self._on_click)
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
    
    def draw_button(self):
        self.delete("all")
        self.create_rounded_rectangle(0, 0, self.width, self.height,
                                       radius=self.corner_radius,
                                       fill=self.current_color,
                                       outline="", tags="button")
        self.create_text(self.width // 2, self.height // 2, 
                        text=self.text, fill="white", 
                        font=self.font, tags="text")
    
    def create_rounded_rectangle(self, x1, y1, x2, y2, radius=8, **kwargs):
        points = []
        if radius > (x2 - x1) / 2:
            radius = (x2 - x1) / 2
        if radius > (y2 - y1) / 2:
            radius = (y2 - y1) / 2
        
        points.append((x1 + radius, y1))
        points.append((x2 - radius, y1))
        points.append((x2, y1))
        points.append((x2, y1 + radius))
        points.append((x2, y2 - radius))
        points.append((x2, y2))
        points.append((x2 - radius, y2))
        points.append((x1 + radius, y2))
        points.append((x1, y2))
        points.append((x1, y2 - radius))
        points.append((x1, y1 + radius))
        points.append((x1, y1))
        
        return self.create_polygon(points, smooth=True, **kwargs)
    
    def _on_click(self, event):
        if self.command:
            self.command()
    
    def _on_enter(self, event):
        self.current_color = self.hover_color
        self.draw_button()
    
    def _on_leave(self, event):
        self.current_color = self.bg_color
        self.draw_button()
    
    def config(self, **kwargs):
        if "text" in kwargs:
            self.text = kwargs["text"]
            self.draw_button()


class BifangMouseKeyboard:
    def __init__(self, root):
        self.root = root
        self.root.title("毕方键鼠大师")
        self.root.geometry("1200x750")
        self.root.minsize(1000, 650)
        self.root.configure(bg=COLORS["bg"])
        
        # 录制状态
        self.recording = False
        self.playing = False
        self.events = []
        self.record_start_time = 0
        self.play_count = 1
        self.current_play = 0
        
        # 精确计时相关
        self.play_start_time = 0
        
        # 脚本存储目录
        self.scripts_dir = self.get_scripts_directory()
        self.ensure_scripts_directory()
        
        # ========== 授权验证 ==========
        if IS_DEBUG:
            self.is_authorized = True
            self.root.title("【调试模式】毕方键鼠大师")
        else:
            self.is_authorized = self.check_authorization()
            if not self.is_authorized:
                self.show_activation_window()
                return
        
        # 创建UI
        self.create_ui()
        
        # 刷新脚本列表
        self.refresh_script_list()
        
        # 事件队列
        self.event_queue = Queue()
        threading.Thread(target=self.process_events, daemon=True).start()
        
        # 键盘监听
        self.keyboard_listener = KeyboardListener(on_press=self.on_press, on_release=self.on_release)
        self.keyboard_listener.start()
        
        # 鼠标监听器
        self.mouse_listener = None
        
        # 控制器
        self.keyboard_controller = keyboard.Controller()
        self.mouse_controller = mouse.Controller()
        
        # 状态栏更新
        self.update_status("就绪 | F8开始录制 F9播放")
        
        # 关闭窗口事件
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)
    
    # ========== 授权验证代码 ==========
    def get_machine_code(self):
        system = platform.system()
        node = platform.node()
        processor = platform.processor()
        raw = f"{system}_{node}_{processor}"
        return hashlib.md5(raw.encode()).hexdigest()[:16]
    
    def get_client_license_path(self):
        documents_path = os.path.expanduser("~/Documents/INTP观察室百宝箱")
        return os.path.join(documents_path, "licenses", "licenses.dat")
    
    def check_authorization(self):
        license_path = self.get_client_license_path()
        if not os.path.exists(license_path):
            return False
        try:
            with open(license_path, 'r', encoding='utf-8') as f:
                encrypted_data = f.read().strip()
            reversed_str = encrypted_data[::-1]
            decoded_bytes = base64.b64decode(reversed_str)
            decoded = decoded_bytes.decode('utf-8')
            data = json.loads(decoded)
            current_machine_code = self.get_machine_code()
            baby_id = "bifangjianshudashi"
            if baby_id in data.get('activated_babies', []):
                license_info = data.get('licenses', {}).get(baby_id, {})
                return license_info.get('machine_code') == current_machine_code
            return False
        except Exception:
            return False
    
    def show_activation_window(self):
        for widget in self.root.winfo_children():
            widget.destroy()
        self.root.configure(bg=COLORS["bg"])
        
        # 激活窗口
        frame = tk.Frame(self.root, bg=COLORS["card"], relief=tk.FLAT)
        frame.place(relx=0.5, rely=0.5, anchor="center", width=400, height=300)
        
        tk.Label(frame, text="🔒", font=("Segoe UI", 48), bg=COLORS["card"], fg=COLORS["warning"]).pack(pady=(30, 10))
        tk.Label(frame, text="毕方键鼠大师", font=("Microsoft YaHei", 18, "bold"), bg=COLORS["card"], fg=COLORS["brand"]).pack()
        tk.Label(frame, text="未激活", font=("Microsoft YaHei", 11), bg=COLORS["card"], fg=COLORS["error"]).pack(pady=5)
        tk.Label(frame, text="请在「INTP观察室·我的百宝箱」中激活", bg=COLORS["card"], fg=COLORS["text_light"]).pack()
        
        btn = RoundedButton(frame, text="关闭", command=self.root.destroy,
                            bg_color=COLORS["brand"], hover_color=COLORS["brand_hover"],
                            width=100, height=32)
        btn.pack(pady=20)
    
    # ========== 脚本存储路径 ==========
    def get_scripts_directory(self):
        documents_path = os.path.expanduser("~/Documents/INTP观察室百宝箱")
        scripts_dir = os.path.join(documents_path, "毕方键鼠大师脚本")
        return scripts_dir
    
    def ensure_scripts_directory(self):
        if not os.path.exists(self.scripts_dir):
            os.makedirs(self.scripts_dir)
    
    # ========== UI 创建 ==========
    def create_ui(self):
        # 主容器
        main_container = tk.Frame(self.root, bg=COLORS["bg"])
        main_container.pack(fill=tk.BOTH, expand=True, padx=12, pady=12)
        
        main_container.grid_rowconfigure(0, weight=0)
        main_container.grid_rowconfigure(1, weight=1)
        main_container.grid_rowconfigure(2, weight=0)
        main_container.grid_columnconfigure(0, weight=1)
        
        # ========== 第0行：品牌栏 ==========
        brand_frame = tk.Frame(main_container, bg=COLORS["card"], relief=tk.FLAT, bd=1)
        brand_frame.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        brand_frame.configure(highlightbackground=COLORS["border"], highlightthickness=1)
        
        tk.Label(brand_frame, text="🧠", font=("Segoe UI", 20), bg=COLORS["card"]).pack(side=tk.LEFT, padx=(15, 5), pady=8)
        tk.Label(brand_frame, text="INTP观察室", font=("Microsoft YaHei", 12, "bold"),
                bg=COLORS["card"], fg=COLORS["brand"]).pack(side=tk.LEFT)
        tk.Label(brand_frame, text="· 毕方键鼠大师", font=("Microsoft YaHei", 11),
                bg=COLORS["card"], fg=COLORS["text_light"]).pack(side=tk.LEFT, padx=(5, 0))
        
        website_btn = tk.Label(brand_frame, text="🌐 intpwatch.cn", font=("Microsoft YaHei", 9),
                               bg=COLORS["card"], fg=COLORS["brand"], cursor="hand2")
        website_btn.pack(side=tk.RIGHT, padx=15)
        website_btn.bind("<Button-1>", lambda e: webbrowser.open("https://intpwatch.cn"))
        
        # ========== 第1行：主内容区 ==========
        content_frame = tk.Frame(main_container, bg=COLORS["bg"])
        content_frame.grid(row=1, column=0, sticky="nsew")
        content_frame.grid_rowconfigure(0, weight=1)
        content_frame.grid_columnconfigure(0, weight=3)
        content_frame.grid_columnconfigure(1, weight=1)
        
        # ========== 左侧面板 ==========
        left_panel = tk.Frame(content_frame, bg=COLORS["bg"])
        left_panel.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        left_panel.grid_rowconfigure(0, weight=0)
        left_panel.grid_rowconfigure(1, weight=1)
        left_panel.grid_columnconfigure(0, weight=1)
        
        # 控制栏
        control_frame = tk.Frame(left_panel, bg=COLORS["card"], relief=tk.FLAT, bd=1)
        control_frame.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        control_frame.configure(highlightbackground=COLORS["border"], highlightthickness=1)
        
        # 第一行按钮
        row1 = tk.Frame(control_frame, bg=COLORS["card"])
        row1.pack(fill=tk.X, padx=12, pady=(10, 5))
        
        self.record_btn = RoundedButton(row1, "开始录制 (F8)", self.toggle_recording,
                                        bg_color=COLORS["error"], hover_color="#DC2626", width=110, height=32)
        self.record_btn.pack(side=tk.LEFT, padx=3)
        
        self.play_btn = RoundedButton(row1, "开始播放 (F9)", self.toggle_playing,
                                      bg_color=COLORS["success"], hover_color="#059669", width=110, height=32)
        self.play_btn.pack(side=tk.LEFT, padx=3)
        
        self.loop_btn = RoundedButton(row1, "设置循环次数", self.set_play_count,
                                      bg_color=COLORS["brand"], hover_color=COLORS["brand_hover"], width=110, height=32)
        self.loop_btn.pack(side=tk.LEFT, padx=3)
        
        self.count_label = tk.Label(row1, text="循环次数: 1", font=("Microsoft YaHei", 9),
                                    bg=COLORS["card"], fg=COLORS["text"])
        self.count_label.pack(side=tk.LEFT, padx=10)
        
        # 第二行按钮
        row2 = tk.Frame(control_frame, bg=COLORS["card"])
        row2.pack(fill=tk.X, padx=12, pady=(0, 10))
        
        self.save_btn = RoundedButton(row2, "💾 保存脚本", self.save_script,
                                      bg_color=COLORS["brand"], hover_color=COLORS["brand_hover"], width=100, height=32)
        self.save_btn.pack(side=tk.LEFT, padx=3)
        
        self.load_btn = RoundedButton(row2, "📂 加载脚本", self.load_script,
                                      bg_color=COLORS["brand"], hover_color=COLORS["brand_hover"], width=100, height=32)
        self.load_btn.pack(side=tk.LEFT, padx=3)
        
        # 事件列表区域
        event_container = tk.Frame(left_panel, bg=COLORS["card"], relief=tk.FLAT, bd=1)
        event_container.grid(row=1, column=0, sticky="nsew")
        event_container.configure(highlightbackground=COLORS["border"], highlightthickness=1)
        event_container.grid_rowconfigure(0, weight=0)
        event_container.grid_rowconfigure(1, weight=1)
        event_container.grid_columnconfigure(0, weight=1)
        
        # 标题栏
        title_frame = tk.Frame(event_container, bg=COLORS["card"])
        title_frame.grid(row=0, column=0, sticky="ew", padx=12, pady=10)
        
        tk.Label(title_frame, text="📋 事件时间轴", font=("Microsoft YaHei", 11, "bold"),
                 bg=COLORS["card"], fg=COLORS["text"]).pack(side=tk.LEFT)
        
        # 事件计数
        self.event_count_label = tk.Label(title_frame, text="0个事件", font=("Microsoft YaHei", 9),
                                          bg=COLORS["card"], fg=COLORS["text_light"])
        self.event_count_label.pack(side=tk.LEFT, padx=10)
        
        # 按钮区域
        btn_frame = tk.Frame(title_frame, bg=COLORS["card"])
        btn_frame.pack(side=tk.RIGHT)
        
        self.del_selected_btn = RoundedButton(btn_frame, "删除选中", self.delete_selected,
                                              bg_color=COLORS["warning"], hover_color="#D97706", width=80, height=28)
        self.del_selected_btn.pack(side=tk.LEFT, padx=2)
        
        self.clear_all_btn = RoundedButton(btn_frame, "清空全部", self.clear_all,
                                           bg_color=COLORS["text_light"], hover_color="#4B5563", width=80, height=28)
        self.clear_all_btn.pack(side=tk.LEFT, padx=2)
        
        # Treeview
        tree_frame = tk.Frame(event_container, bg=COLORS["card"])
        tree_frame.grid(row=1, column=0, sticky="nsew", padx=12, pady=(0, 12))
        tree_frame.grid_rowconfigure(0, weight=1)
        tree_frame.grid_columnconfigure(0, weight=1)
        
        tree_container = tk.Frame(tree_frame, bg=COLORS["card"])
        tree_container.grid(row=0, column=0, sticky="nsew")
        tree_container.grid_rowconfigure(0, weight=1)
        tree_container.grid_columnconfigure(0, weight=1)
        
        self.tree = ttk.Treeview(tree_container, columns=('index', 'time', 'type', 'details'), show='headings')
        self.tree.heading('index', text='#')
        self.tree.heading('time', text='时间')
        self.tree.heading('type', text='类型')
        self.tree.heading('details', text='详情')
        self.tree.column('index', width=45, anchor='center')
        self.tree.column('time', width=90)
        self.tree.column('type', width=100)
        self.tree.column('details', width=300)
        
        scrollbar = ttk.Scrollbar(tree_container, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscroll=scrollbar.set)
        
        self.tree.grid(row=0, column=0, sticky="nsew")
        scrollbar.grid(row=0, column=1, sticky="ns")
        
        style = ttk.Style()
        style.configure("Treeview", background=COLORS["card"], foreground=COLORS["text"], 
                       rowheight=25, fieldbackground=COLORS["card"])
        style.configure("Treeview.Heading", font=("Microsoft YaHei", 9, "bold"))
        
        self.tree.tag_configure('highlight', background='#E8EEF2')
        self.tree.tag_configure('keyboard', foreground=COLORS["brand"])
        self.tree.tag_configure('mouse', foreground=COLORS["success"])
        self.tree.tag_configure('info', foreground=COLORS["text_light"])
        self.tree.tag_configure('error', foreground=COLORS["error"])
        
        # ========== 右侧面板 ==========
        right_panel = tk.Frame(content_frame, bg=COLORS["bg"])
        right_panel.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
        right_panel.grid_rowconfigure(0, weight=0)
        right_panel.grid_rowconfigure(1, weight=1)
        right_panel.grid_rowconfigure(2, weight=0)
        right_panel.grid_columnconfigure(0, weight=1)
        
        # 脚本标题
        title_frame2 = tk.Frame(right_panel, bg=COLORS["card"], relief=tk.FLAT, bd=1)
        title_frame2.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        title_frame2.configure(highlightbackground=COLORS["border"], highlightthickness=1)
        
        tk.Label(title_frame2, text="📁 脚本管理", font=("Microsoft YaHei", 11, "bold"),
                 bg=COLORS["card"], fg=COLORS["text"]).pack(side=tk.LEFT, padx=12, pady=10)
        
        refresh_btn = RoundedButton(title_frame2, "🔄", self.refresh_script_list,
                                    bg_color=COLORS["brand"], hover_color=COLORS["brand_hover"], width=32, height=28)
        refresh_btn.pack(side=tk.RIGHT, padx=10, pady=6)
        
        # 脚本列表容器
        script_container = tk.Frame(right_panel, bg=COLORS["card"], relief=tk.FLAT, bd=1)
        script_container.grid(row=1, column=0, sticky="nsew")
        script_container.configure(highlightbackground=COLORS["border"], highlightthickness=1)
        script_container.grid_rowconfigure(0, weight=0)
        script_container.grid_rowconfigure(1, weight=1)
        script_container.grid_columnconfigure(0, weight=1)
        
        # 搜索框
        search_frame = tk.Frame(script_container, bg=COLORS["card"])
        search_frame.grid(row=0, column=0, sticky="ew", padx=10, pady=10)
        
        tk.Label(search_frame, text="🔍", bg=COLORS["card"], fg=COLORS["text_light"]).pack(side=tk.LEFT)
        self.search_var = tk.StringVar()
        self.search_var.trace('w', lambda *args: self.refresh_script_list())
        search_entry = tk.Entry(search_frame, textvariable=self.search_var, font=("Microsoft YaHei", 9),
                                bg=COLORS["bg"], relief=tk.FLAT, highlightthickness=1)
        search_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=8)
        
        # 脚本Treeview
        script_tree_frame = tk.Frame(script_container, bg=COLORS["card"])
        script_tree_frame.grid(row=1, column=0, sticky="nsew", padx=10, pady=(0, 10))
        script_tree_frame.grid_rowconfigure(0, weight=1)
        script_tree_frame.grid_columnconfigure(0, weight=1)
        
        script_tree_container = tk.Frame(script_tree_frame, bg=COLORS["card"])
        script_tree_container.grid(row=0, column=0, sticky="nsew")
        script_tree_container.grid_rowconfigure(0, weight=1)
        script_tree_container.grid_columnconfigure(0, weight=1)
        
        self.script_tree = ttk.Treeview(script_tree_container, columns=('name', 'count', 'modified'), show='headings')
        self.script_tree.heading('name', text='脚本名称')
        self.script_tree.heading('count', text='事件')
        self.script_tree.heading('modified', text='修改日期')
        self.script_tree.column('name', width=120)
        self.script_tree.column('count', width=45, anchor='center')
        self.script_tree.column('modified', width=80, anchor='center')
        
        script_scroll = ttk.Scrollbar(script_tree_container, orient=tk.VERTICAL, command=self.script_tree.yview)
        self.script_tree.configure(yscroll=script_scroll.set)
        
        self.script_tree.grid(row=0, column=0, sticky="nsew")
        script_scroll.grid(row=0, column=1, sticky="ns")
        
        self.script_tree.bind('<Double-1>', self.on_script_double_click)
        self.script_tree.bind('<Button-3>', self.on_script_right_click)
        
        # 脚本操作按钮
        btn_frame2 = tk.Frame(script_container, bg=COLORS["card"])
        btn_frame2.grid(row=2, column=0, sticky="ew", padx=10, pady=(0, 10))
        
        self.load_script_btn = RoundedButton(btn_frame2, "加载选中", self.load_selected_script,
                                             bg_color=COLORS["brand"], hover_color=COLORS["brand_hover"], width=90, height=30)
        self.load_script_btn.pack(side=tk.LEFT, padx=3)
        
        self.del_script_btn = RoundedButton(btn_frame2, "删除选中", self.delete_selected_script,
                                            bg_color=COLORS["warning"], hover_color="#D97706", width=90, height=30)
        self.del_script_btn.pack(side=tk.LEFT, padx=3)
        
        # ========== 第2行：状态栏 ==========
        status_frame = tk.Frame(main_container, bg=COLORS["card"], relief=tk.FLAT, bd=1)
        status_frame.grid(row=2, column=0, sticky="ew", pady=(12, 0))
        status_frame.configure(highlightbackground=COLORS["border"], highlightthickness=1)
        
        self.status_var = tk.StringVar()
        self.status_var.set("就绪 | F8开始录制 F9播放")
        tk.Label(status_frame, textvariable=self.status_var, font=("Microsoft YaHei", 9),
                 bg=COLORS["card"], fg=COLORS["text_light"], anchor=tk.W).pack(side=tk.LEFT, padx=12, pady=8)
        
        tk.Label(status_frame, text="© 2025 INTP观察室", font=("Microsoft YaHei", 8),
                 bg=COLORS["card"], fg=COLORS["text_light"]).pack(side=tk.RIGHT, padx=12)
    
    def update_status(self, message):
        self.status_var.set(message)
    
    def update_event_count(self):
        self.event_count_label.config(text=f"{len(self.events)}个事件")
    
    # ========== 事件列表管理 ==========
    def delete_selected(self):
        selected_items = self.tree.selection()
        if not selected_items:
            messagebox.showinfo("提示", "请先选中要删除的事件", parent=self.root)
            return
        
        for item in reversed(selected_items):
            index = int(self.tree.index(item))
            del self.events[index]
            self.tree.delete(item)
        
        self.reindex_events()
        self.update_event_count()
        self.update_status(f"已删除 {len(selected_items)} 个事件，剩余 {len(self.events)} 个")
    
    def clear_all(self):
        if self.recording or self.playing:
            messagebox.showwarning("警告", "请先停止录制或播放", parent=self.root)
            return
        if not self.events:
            return
        if messagebox.askyesno("确认", "确定要清空所有事件吗？", parent=self.root):
            self.events = []
            self.tree.delete(*self.tree.get_children())
            self.update_event_count()
            self.update_status("已清空所有事件")
    
    def reindex_events(self):
        for i, item in enumerate(self.tree.get_children()):
            values = list(self.tree.item(item, 'values'))
            values[0] = str(i + 1)
            self.tree.item(item, values=values)
    
    # ========== 脚本管理 ==========
    def refresh_script_list(self):
        for item in self.script_tree.get_children():
            self.script_tree.delete(item)
        
        if not os.path.exists(self.scripts_dir):
            return
        
        search_text = self.search_var.get().lower()
        
        for filename in os.listdir(self.scripts_dir):
            if filename.endswith('.bifang'):
                if search_text and search_text not in filename.lower():
                    continue
                    
                file_path = os.path.join(self.scripts_dir, filename)
                script_name = filename.replace('.bifang', '')
                mtime = os.path.getmtime(file_path)
                modified = time.strftime("%Y-%m-%d", time.localtime(mtime))
                
                try:
                    with open(file_path, 'r', encoding='utf-8') as f:
                        data = json.load(f)
                        event_count = data.get('event_count', len(data.get('events', [])))
                except:
                    event_count = '?'
                
                self.script_tree.insert('', 'end', values=(script_name, event_count, modified), tags=(file_path,))
    
    def on_script_double_click(self, event):
        selected = self.script_tree.selection()
        if selected:
            item = selected[0]
            values = self.script_tree.item(item, 'values')
            script_name = values[0]
            self.load_script_by_name(script_name)
    
    def on_script_right_click(self, event):
        item = self.script_tree.identify_row(event.y)
        if item:
            self.script_tree.selection_set(item)
            menu = tk.Menu(self.root, tearoff=0)
            menu.add_command(label="加载脚本", command=self.load_selected_script)
            menu.add_separator()
            menu.add_command(label="删除脚本", command=self.delete_selected_script)
            menu.post(event.x_root, event.y_root)
    
    def load_selected_script(self):
        selected = self.script_tree.selection()
        if not selected:
            messagebox.showinfo("提示", "请先选中一个脚本", parent=self.root)
            return
        item = selected[0]
        values = self.script_tree.item(item, 'values')
        script_name = values[0]
        self.load_script_by_name(script_name)
    
    def load_script_by_name(self, script_name):
        file_path = os.path.join(self.scripts_dir, f"{script_name}.bifang")
        self.load_script_from_path(file_path)
    
    def load_script_from_path(self, file_path):
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                script_data = json.load(f)
            
            self.events = []
            self.tree.delete(*self.tree.get_children())
            
            for i, event in enumerate(script_data.get('events', [])):
                self.events.append(event)
                self.display_event(event, i + 1)
            
            self.update_event_count()
            script_name = os.path.basename(file_path).replace('.bifang', '')
            self.update_status(f"已加载脚本: {script_name} (共{len(self.events)}个事件)")
            messagebox.showinfo("加载成功", f"脚本「{script_name}」加载完成\n事件数量: {len(self.events)}", parent=self.root)
        except Exception as e:
            messagebox.showerror("加载失败", f"加载脚本时出错:\n{str(e)}", parent=self.root)
    
    def delete_selected_script(self):
        selected = self.script_tree.selection()
        if not selected:
            messagebox.showinfo("提示", "请先选中要删除的脚本", parent=self.root)
            return
        
        item = selected[0]
        values = self.script_tree.item(item, 'values')
        script_name = values[0]
        file_path = os.path.join(self.scripts_dir, f"{script_name}.bifang")
        
        if messagebox.askyesno("确认删除", f"确定要删除脚本「{script_name}」吗？", parent=self.root):
            try:
                os.remove(file_path)
                self.refresh_script_list()
                self.update_status(f"已删除脚本: {script_name}")
                messagebox.showinfo("删除成功", f"脚本「{script_name}」已删除", parent=self.root)
            except Exception as e:
                messagebox.showerror("删除失败", f"删除时出错:\n{str(e)}", parent=self.root)
    
    def save_script(self):
        if not self.events:
            messagebox.showwarning("警告", "没有录制的事件可保存", parent=self.root)
            return
        
        script_name = simpledialog.askstring("保存脚本", "请输入脚本名称:", parent=self.root)
        if not script_name:
            return
        
        invalid_chars = '<>:"/\\|?*'
        for char in invalid_chars:
            script_name = script_name.replace(char, '_')
        
        file_path = os.path.join(self.scripts_dir, f"{script_name}.bifang")
        
        if os.path.exists(file_path):
            overwrite = messagebox.askyesno("文件已存在", f"脚本「{script_name}」已存在，是否覆盖？", parent=self.root)
            if not overwrite:
                return
        
        try:
            script_data = {
                'name': script_name,
                'created_at': time.strftime("%Y-%m-%d %H:%M:%S"),
                'event_count': len(self.events),
                'events': self.events
            }
            with open(file_path, 'w', encoding='utf-8') as f:
                json.dump(script_data, f, ensure_ascii=False, indent=2)
            
            self.refresh_script_list()
            self.update_status(f"脚本已保存: {script_name}")
            messagebox.showinfo("保存成功", f"脚本「{script_name}」已保存", parent=self.root)
        except Exception as e:
            messagebox.showerror("保存失败", f"保存脚本时出错:\n{str(e)}", parent=self.root)
    
    def load_script(self):
        file_path = filedialog.askopenfilename(
            title="选择脚本文件",
            initialdir=self.scripts_dir,
            filetypes=[("毕方键鼠脚本", "*.bifang"), ("所有文件", "*.*")]
        )
        if file_path:
            self.load_script_from_path(file_path)
    
    # ========== 录制和播放控制 ==========
    def toggle_recording(self):
        if not self.recording:
            self.start_recording()
        else:
            self.stop_recording()
    
    def toggle_playing(self):
        if not self.playing:
            self.start_playing()
        else:
            self.stop_playing()
    
    def start_recording(self):
        if self.playing:
            messagebox.showwarning("警告", "请先停止播放", parent=self.root)
            return
        
        # 检查事件数量限制
        if len(self.events) >= MAX_EVENTS:
            messagebox.showwarning("警告", f"事件数已达上限 {MAX_EVENTS}，请清空后重试", parent=self.root)
            return
        
        self.recording = True
        self.events = []
        self.record_start_time = time.time()
        self.tree.delete(*self.tree.get_children())
        self.record_btn.config(text="停止录制 (F8)", bg_color="#DC2626")
        self.update_status("录制中... 按F8停止")
        self.update_event_count()
        
        self.mouse_listener = mouse.Listener(on_move=self.on_move, on_click=self.on_click, on_scroll=self.on_scroll)
        self.mouse_listener.start()
        
        self.add_event({'type': 'info', 'message': "开始录制", 'time': 0})
    
    def stop_recording(self):
        self.recording = False
        if self.mouse_listener:
            self.mouse_listener.stop()
        self.record_btn.config(text="开始录制 (F8)", bg_color=COLORS["error"])
        self.update_status(f"录制完成，共 {len(self.events)} 个事件")
        self.add_event({'type': 'info', 'message': "结束录制", 'time': time.time() - self.record_start_time})
    
    def set_play_count(self):
        count = simpledialog.askinteger("设置循环次数", "请输入循环次数(1-9999):", parent=self.root, minvalue=1, maxvalue=9999)
        if count:
            self.play_count = count
            self.count_label.config(text=f"循环次数: {count}")
            self.update_status(f"循环次数已设置为 {count} 次")
    
    def start_playing(self):
        if self.recording:
            messagebox.showwarning("警告", "请先停止录制", parent=self.root)
            return
        if not self.events:
            messagebox.showwarning("警告", "没有录制的事件可播放", parent=self.root)
            return
        
        self.playing = True
        self.current_play = 0
        self.play_btn.config(text="停止播放 (F9)", bg_color="#059669")
        self.update_status(f"播放中... (0/{self.play_count})")
        
        play_thread = threading.Thread(target=self.play_events_precise)
        play_thread.daemon = True
        play_thread.start()
    
    def stop_playing(self):
        self.playing = False
        self.play_btn.config(text="开始播放 (F9)", bg_color=COLORS["success"])
        self.update_status(f"播放停止 (已播放 {self.current_play} 次)")
    
    def play_events_precise(self):
        """精确播放事件 - 修复时间漂移问题"""
        while self.playing and self.current_play < self.play_count:
            self.current_play += 1
            self.update_status(f"播放中... ({self.current_play}/{self.play_count})")
            self.event_queue.put(('highlight', None))
            
            # 获取第一个有效事件的时间作为基准
            start_time = None
            for e in self.events:
                if e['type'] not in ('info', 'error'):
                    start_time = e['time']
                    break
            
            if start_time is None:
                break
            
            # 记录播放开始时间
            play_start = time.perf_counter()
            
            for event in self.events:
                if not self.playing:
                    break
                
                self.event_queue.put(('highlight', event))
                
                # 精确计算等待时间
                target_delay = event['time'] - start_time
                if target_delay > 0:
                    elapsed = time.perf_counter() - play_start
                    wait_time = target_delay - elapsed
                    if wait_time > 0:
                        if wait_time > 0.01:
                            time.sleep(wait_time - 0.001)
                        # 忙等待最后1ms，提高精度
                        while time.perf_counter() - play_start < target_delay:
                            pass
                
                try:
                    if event['type'] == 'key_press':
                        self.keyboard_controller.press(self.get_key_from_str(event['key']))
                    elif event['type'] == 'key_release':
                        self.keyboard_controller.release(self.get_key_from_str(event['key']))
                    elif event['type'] == 'mouse_move':
                        self.mouse_controller.position = (event['x'], event['y'])
                    elif event['type'] == 'mouse_click':
                        self.mouse_controller.position = (event['x'], event['y'])
                        button = Button.left if event['button'] == 'Button.left' else Button.right
                        if event['action'] == 'press':
                            self.mouse_controller.press(button)
                        else:
                            self.mouse_controller.release(button)
                    elif event['type'] == 'mouse_scroll':
                        self.mouse_controller.position = (event['x'], event['y'])
                        self.mouse_controller.scroll(event['dx'], event['dy'])
                except Exception as e:
                    self.event_queue.put(('error', f"播放错误: {str(e)}"))
                    continue
            
            if not self.playing:
                break
        
        self.event_queue.put(('stop_playing', None))
    
    def get_key_from_str(self, key_str):
        try:
            if hasattr(Key, key_str):
                return getattr(Key, key_str)
            elif key_str.startswith('Key.'):
                return Key[key_str[4:]]
            else:
                return keyboard.KeyCode.from_char(key_str)
        except:
            return keyboard.KeyCode.from_char(key_str)
    
    # ========== 事件处理 ==========
    def on_press(self, key):
        if key == keyboard.Key.f8:
            self.toggle_recording()
            return True
        elif key == keyboard.Key.f9:
            self.toggle_playing()
            return True
        
        if not self.recording:
            return
        
        # 检查事件数量限制
        if len(self.events) >= MAX_EVENTS:
            self.stop_recording()
            self.event_queue.put(('error', f"事件数已达上限 {MAX_EVENTS}，录制已停止"))
            return
        
        try:
            key_str = str(key).replace("'", "")
            if key_str.lower() in ['key.f8', 'key.f9', 'f8', 'f9']:
                return
            
            event = {
                'type': 'key_press',
                'key': key_str,
                'time': time.time() - self.record_start_time
            }
            self.add_event(event)
        except Exception as e:
            self.add_event({
                'type': 'error',
                'message': f"键盘按下事件错误: {str(e)}",
                'time': time.time() - self.record_start_time
            })
    
    def on_release(self, key):
        if key in [keyboard.Key.f8, keyboard.Key.f9]:
            return
        
        if not self.recording:
            return
        
        try:
            key_str = str(key).replace("'", "")
            event = {
                'type': 'key_release',
                'key': key_str,
                'time': time.time() - self.record_start_time
            }
            self.add_event(event)
        except Exception as e:
            self.add_event({
                'type': 'error',
                'message': f"键盘释放事件错误: {str(e)}",
                'time': time.time() - self.record_start_time
            })
    
    def on_move(self, x, y):
        if not self.recording:
            return
        # 限制鼠标移动事件的频率（每50ms记录一次，避免事件过多）
        if hasattr(self, '_last_move_time') and time.time() - self._last_move_time < 0.05:
            return
        self._last_move_time = time.time()
        
        event = {
            'type': 'mouse_move',
            'x': x,
            'y': y,
            'time': time.time() - self.record_start_time
        }
        self.add_event(event)
    
    def on_click(self, x, y, button, pressed):
        if not self.recording:
            return
        event = {
            'type': 'mouse_click',
            'x': x,
            'y': y,
            'button': str(button),
            'action': 'press' if pressed else 'release',
            'time': time.time() - self.record_start_time
        }
        self.add_event(event)
    
    def on_scroll(self, x, y, dx, dy):
        if not self.recording:
            return
        event = {
            'type': 'mouse_scroll',
            'x': x,
            'y': y,
            'dx': dx,
            'dy': dy,
            'time': time.time() - self.record_start_time
        }
        self.add_event(event)
    
    def add_event(self, event):
        self.events.append(event)
        self.event_queue.put(('add', event))
        self.update_event_count()
    
    def process_events(self):
        while True:
            try:
                event_type, event = self.event_queue.get_nowait()
                if event_type == 'add':
                    self.display_event(event, len(self.events))
                elif event_type == 'highlight':
                    self.highlight_event(event)
                elif event_type == 'error':
                    self.update_status(event)
                elif event_type == 'stop_playing':
                    self.stop_playing()
            except:
                pass
            self.root.update()
            time.sleep(0.05)
    
    def display_event(self, event, index):
        time_str = f"{event['time']:.3f}s"
        
        if event['type'] == 'key_press':
            type_str, details, tags = "键盘按下", event['key'], ('keyboard',)
        elif event['type'] == 'key_release':
            type_str, details, tags = "键盘释放", event['key'], ('keyboard',)
        elif event['type'] == 'mouse_move':
            type_str, details, tags = "鼠标移动", f"({event['x']}, {event['y']})", ('mouse',)
        elif event['type'] == 'mouse_click':
            action = "按下" if event['action'] == 'press' else "释放"
            type_str, details, tags = f"鼠标{action}", f"{event['button']} at ({event['x']}, {event['y']})", ('mouse',)
        elif event['type'] == 'mouse_scroll':
            type_str, details, tags = "鼠标滚动", f"({event['dx']}, {event['dy']}) at ({event['x']}, {event['y']})", ('mouse',)
        elif event['type'] == 'info':
            type_str, details, tags = "信息", event['message'], ('info',)
        elif event['type'] == 'error':
            type_str, details, tags = "错误", event['message'], ('error',)
        else:
            type_str, details, tags = "未知", str(event), ()
        
        item = self.tree.insert('', tk.END, values=(index, time_str, type_str, details), tags=tags)
        self.tree.see(item)
    
    def highlight_event(self, event):
        for item in self.tree.get_children():
            tags = list(self.tree.item(item, 'tags'))
            if 'highlight' in tags:
                tags.remove('highlight')
                self.tree.item(item, tags=tuple(tags))
        
        if event:
            for i, e in enumerate(self.events):
                if e == event:
                    item = self.tree.get_children()[i]
                    tags = list(self.tree.item(item, 'tags'))
                    tags.append('highlight')
                    self.tree.item(item, tags=tuple(tags))
                    self.tree.see(item)
                    break
    
    def on_closing(self):
        if self.recording:
            self.stop_recording()
        if self.playing:
            self.stop_playing()
        if self.keyboard_listener:
            self.keyboard_listener.stop()
        self.root.destroy()


def main():
    root = tk.Tk()
    root.attributes('-topmost', True)
    root.after(100, lambda: root.attributes('-topmost', False))
    app = BifangMouseKeyboard(root)
    root.mainloop()


if __name__ == "__main__":
    main()
