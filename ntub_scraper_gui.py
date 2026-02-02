#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
NTUB 訊息公告爬蟲 - GUI 版本
國立臺北商業大學 (www.ntub.edu.tw) 公告搜尋工具

功能：
- 圖形化介面，輸入關鍵字搜尋
- 支援最舊日期過濾
- 結果以表格顯示，連結可點擊
"""

import threading
import webbrowser
import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime
from typing import Optional

# 匯入爬蟲核心邏輯
from ntub_scraper import NTUBScraper


class NTUBScraperGUI:
    """NTUB 爬蟲 GUI 應用程式"""

    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("NTUB 訊息公告搜尋")
        self.root.geometry("900x600")
        self.root.minsize(700, 500)
        
        # 設定樣式
        self.style = ttk.Style()
        self.style.theme_use('clam')
        
        # 儲存結果
        self.results = []
        
        self._create_widgets()
        
    def _create_widgets(self):
        """建立 GUI 元件"""
        
        # 主框架
        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        # === 搜尋區域 ===
        search_frame = ttk.LabelFrame(main_frame, text="搜尋設定", padding="10")
        search_frame.pack(fill=tk.X, pady=(0, 10))
        
        # 關鍵字輸入
        keyword_frame = ttk.Frame(search_frame)
        keyword_frame.pack(fill=tk.X, pady=5)
        
        ttk.Label(keyword_frame, text="關鍵字：").pack(side=tk.LEFT)
        self.keyword_var = tk.StringVar()
        self.keyword_entry = ttk.Entry(keyword_frame, textvariable=self.keyword_var, width=40)
        self.keyword_entry.pack(side=tk.LEFT, padx=(5, 20))
        self.keyword_entry.bind("<Return>", lambda e: self._start_search())
        
        # 最舊日期輸入
        ttk.Label(keyword_frame, text="最舊日期 (YYYY-MM-DD)：").pack(side=tk.LEFT)
        self.date_var = tk.StringVar()
        self.date_entry = ttk.Entry(keyword_frame, textvariable=self.date_var, width=15)
        self.date_entry.pack(side=tk.LEFT, padx=(5, 0))
        
        # 類別選擇與搜尋按鈕
        control_frame = ttk.Frame(search_frame)
        control_frame.pack(fill=tk.X, pady=5)
        
        ttk.Label(control_frame, text="類別：").pack(side=tk.LEFT)
        self.category_var = tk.StringVar(value="訊息公告")
        categories = list(NTUBScraper.CATEGORIES.keys())
        self.category_combo = ttk.Combobox(
            control_frame, 
            textvariable=self.category_var,
            values=categories,
            state="readonly",
            width=15
        )
        self.category_combo.pack(side=tk.LEFT, padx=(5, 20))
        
        # 最大頁數
        ttk.Label(control_frame, text="最大頁數：").pack(side=tk.LEFT)
        self.max_pages_var = tk.StringVar(value="5")
        self.max_pages_spin = ttk.Spinbox(
            control_frame,
            from_=1,
            to=20,
            textvariable=self.max_pages_var,
            width=5
        )
        self.max_pages_spin.pack(side=tk.LEFT, padx=(5, 20))
        
        # 搜尋按鈕
        self.search_btn = ttk.Button(
            control_frame, 
            text="🔍 搜尋",
            command=self._start_search
        )
        self.search_btn.pack(side=tk.LEFT, padx=10)
        
        # === 狀態列 ===
        self.status_var = tk.StringVar(value="請輸入關鍵字開始搜尋")
        self.status_label = ttk.Label(main_frame, textvariable=self.status_var)
        self.status_label.pack(fill=tk.X, pady=5)
        
        # 進度條
        self.progress = ttk.Progressbar(main_frame, mode='indeterminate')
        self.progress.pack(fill=tk.X, pady=5)
        
        # === 結果表格 ===
        result_frame = ttk.LabelFrame(main_frame, text="搜尋結果", padding="10")
        result_frame.pack(fill=tk.BOTH, expand=True)
        
        # 建立 Treeview 表格
        columns = ("title", "date", "url")
        self.tree = ttk.Treeview(result_frame, columns=columns, show="headings", selectmode="browse")
        
        # 設定欄位標題
        self.tree.heading("title", text="標題")
        self.tree.heading("date", text="日期")
        self.tree.heading("url", text="連結")
        
        # 設定欄位寬度
        self.tree.column("title", width=400, minwidth=200)
        self.tree.column("date", width=100, minwidth=80)
        self.tree.column("url", width=300, minwidth=150)
        
        # 捲動軸
        scrollbar_y = ttk.Scrollbar(result_frame, orient=tk.VERTICAL, command=self.tree.yview)
        scrollbar_x = ttk.Scrollbar(result_frame, orient=tk.HORIZONTAL, command=self.tree.xview)
        self.tree.configure(yscrollcommand=scrollbar_y.set, xscrollcommand=scrollbar_x.set)
        
        # 排列
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar_y.pack(side=tk.RIGHT, fill=tk.Y)
        scrollbar_x.pack(side=tk.BOTTOM, fill=tk.X)
        
        # 雙擊開啟連結
        self.tree.bind("<Double-1>", self._on_double_click)
        
        # 右鍵選單
        self.context_menu = tk.Menu(self.root, tearoff=0)
        self.context_menu.add_command(label="開啟連結", command=self._open_selected_link)
        self.context_menu.add_command(label="複製標題", command=self._copy_title)
        self.context_menu.add_command(label="複製連結", command=self._copy_url)
        self.tree.bind("<Button-3>", self._show_context_menu)
        
        # === 底部操作區 ===
        bottom_frame = ttk.Frame(main_frame)
        bottom_frame.pack(fill=tk.X, pady=(10, 0))
        
        self.result_count_var = tk.StringVar(value="")
        ttk.Label(bottom_frame, textvariable=self.result_count_var).pack(side=tk.LEFT)
        
        ttk.Button(bottom_frame, text="清除結果", command=self._clear_results).pack(side=tk.RIGHT)

    def _start_search(self):
        """開始搜尋（在背景執行緒中進行）"""
        keyword = self.keyword_var.get().strip()
        if not keyword:
            messagebox.showwarning("警告", "請輸入搜尋關鍵字！")
            return
        
        # 禁用搜尋按鈕，顯示進度
        self.search_btn.config(state="disabled")
        self.progress.start()
        self.status_var.set("正在搜尋中，請稍候...")
        self._clear_results()
        
        # 在背景執行緒中執行爬蟲
        thread = threading.Thread(target=self._do_search, daemon=True)
        thread.start()
    
    def _do_search(self):
        """執行搜尋（背景執行緒）"""
        try:
            keyword = self.keyword_var.get().strip()
            oldest_date = self.date_var.get().strip() or None
            category = self.category_var.get()
            max_pages = int(self.max_pages_var.get())
            
            # 建立爬蟲並搜尋
            scraper = NTUBScraper(headless=True)
            try:
                results = scraper.search(
                    keyword=keyword,
                    oldest_date=oldest_date,
                    category=category,
                    max_pages=max_pages
                )
                self.results = results
                
                # 在主執行緒更新 UI
                self.root.after(0, self._update_results, results)
                
            finally:
                scraper.close()
                
        except Exception as e:
            self.root.after(0, lambda: messagebox.showerror("錯誤", f"搜尋時發生錯誤：\n{str(e)}"))
            self.root.after(0, self._search_complete)
    
    def _update_results(self, results: list):
        """更新結果表格"""
        for ann in results:
            self.tree.insert("", tk.END, values=(
                ann["title"],
                ann.get("date_str", ""),
                ann["url"]
            ))
        
        self.result_count_var.set(f"共找到 {len(results)} 筆結果")
        self._search_complete()
    
    def _search_complete(self):
        """搜尋完成，恢復 UI"""
        self.progress.stop()
        self.search_btn.config(state="normal")
        self.status_var.set("搜尋完成")
    
    def _clear_results(self):
        """清除結果"""
        for item in self.tree.get_children():
            self.tree.delete(item)
        self.results = []
        self.result_count_var.set("")
    
    def _on_double_click(self, event):
        """雙擊開啟連結"""
        self._open_selected_link()
    
    def _open_selected_link(self):
        """開啟選中項目的連結"""
        selection = self.tree.selection()
        if selection:
            item = self.tree.item(selection[0])
            url = item["values"][2]
            if url:
                webbrowser.open(url)
    
    def _show_context_menu(self, event):
        """顯示右鍵選單"""
        # 選中點擊的項目
        item = self.tree.identify_row(event.y)
        if item:
            self.tree.selection_set(item)
            self.context_menu.tk_popup(event.x_root, event.y_root)
    
    def _copy_title(self):
        """複製選中項目的標題"""
        selection = self.tree.selection()
        if selection:
            item = self.tree.item(selection[0])
            title = item["values"][0]
            self.root.clipboard_clear()
            self.root.clipboard_append(title)
    
    def _copy_url(self):
        """複製選中項目的連結"""
        selection = self.tree.selection()
        if selection:
            item = self.tree.item(selection[0])
            url = item["values"][2]
            self.root.clipboard_clear()
            self.root.clipboard_append(url)


def main():
    root = tk.Tk()
    app = NTUBScraperGUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()
