#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
NTUB 訊息公告爬蟲程式
國立臺北商業大學 (www.ntub.edu.tw) 公告搜尋工具

功能：
- 支援關鍵字搜尋（substring 模式）
- 支援最舊日期過濾（只抓取 >= 指定日期的公告）
- 自動處理動態分頁（點擊下一頁按鈕）
"""

import argparse
import re
import time
from datetime import datetime
from typing import Optional

from bs4 import BeautifulSoup
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait
from webdriver_manager.chrome import ChromeDriverManager


class NTUBScraper:
    """NTUB 網站公告爬蟲"""

    BASE_URL = "https://www.ntub.edu.tw"
    
    # 公告類別對應的 tab id
    CATEGORIES = {
        "訊息公告": "cmb_157_0",
        "學術研討": "cmb_157_1",
        "產學合作": "cmb_157_2",
        "推廣教育": "cmb_157_3",
        "招生動態": "cmb_157_4",
        "徵才快訊": "cmb_157_5",
        "桃園校區": "cmb_157_6",
    }

    def __init__(self, headless: bool = True):
        """
        初始化爬蟲
        
        Args:
            headless: 是否使用無頭模式（不顯示瀏覽器視窗）
        """
        self.driver = self._init_driver(headless)
        self.wait = WebDriverWait(self.driver, 10)

    def _init_driver(self, headless: bool) -> webdriver.Chrome:
        """初始化 Chrome WebDriver"""
        options = Options()
        if headless:
            options.add_argument("--headless=new")
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--disable-gpu")
        options.add_argument("--window-size=1920,1080")
        options.add_argument("--lang=zh-TW")
        
        service = Service(ChromeDriverManager().install())
        return webdriver.Chrome(service=service, options=options)

    def _parse_date(self, date_str: str) -> Optional[datetime]:
        """
        解析日期字串
        
        支援格式：
        - 2026-01-15
        - 2026/01/15
        - 115.01.15 (民國年)
        - 115/01/15 (民國年)
        """
        date_str = date_str.strip()
        
        # 嘗試西元年格式
        for fmt in ["%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d"]:
            try:
                return datetime.strptime(date_str, fmt)
            except ValueError:
                continue
        
        # 嘗試民國年格式 (115.01.15 or 115/01/15 or 115-01-15)
        match = re.match(r"(\d{2,3})[./-](\d{1,2})[./-](\d{1,2})", date_str)
        if match:
            year = int(match.group(1)) + 1911  # 民國轉西元
            month = int(match.group(2))
            day = int(match.group(3))
            try:
                return datetime(year, month, day)
            except ValueError:
                pass
        
        return None

    def _extract_announcements_from_page(self) -> list[dict]:
        """從當前頁面提取公告列表"""
        announcements = []
        soup = BeautifulSoup(self.driver.page_source, "html.parser")
        
        # 尋找公告列表容器 - 嘗試多種選擇器
        # NTUB 網站的公告可能在 table 或 ul/li 結構中
        
        # 方法1: 尋找包含連結和日期的列表項目
        for item in soup.select("div.d-item, li.d-item, tr.d-item"):
            title_elem = item.select_one("a")
            date_elem = item.select_one(".d-date, .mdate, span")
            
            if title_elem:
                announcement = {
                    "title": title_elem.get_text(strip=True),
                    "url": title_elem.get("href", ""),
                    "date": None,
                    "date_str": ""
                }
                
                if date_elem:
                    date_str = date_elem.get_text(strip=True)
                    announcement["date_str"] = date_str
                    announcement["date"] = self._parse_date(date_str)
                
                # 確保 URL 是完整的
                if announcement["url"] and not announcement["url"].startswith("http"):
                    announcement["url"] = self.BASE_URL + announcement["url"]
                
                announcements.append(announcement)
        
        # 方法2: 如果上面沒找到，嘗試其他結構
        if not announcements:
            # 尋找活動區塊的連結
            for link in soup.select("div.mtitle a, div.mlist a, .i-lnk a"):
                title = link.get_text(strip=True)
                url = link.get("href", "")
                
                if title and url:
                    # 嘗試從附近的元素找日期
                    parent = link.parent
                    date_elem = parent.select_one(".mdate") if parent else None
                    
                    announcement = {
                        "title": title,
                        "url": url if url.startswith("http") else self.BASE_URL + url,
                        "date": None,
                        "date_str": ""
                    }
                    
                    if date_elem:
                        date_str = date_elem.get_text(strip=True)
                        announcement["date_str"] = date_str
                        announcement["date"] = self._parse_date(date_str)
                    
                    announcements.append(announcement)
        
        # 方法3: 更通用的方式 - 找所有看起來像公告的連結
        if not announcements:
            for link in soup.select("a[href*='404-']"):
                title = link.get_text(strip=True)
                url = link.get("href", "")
                
                if title and len(title) > 5:  # 過濾太短的標題
                    announcement = {
                        "title": title,
                        "url": url if url.startswith("http") else self.BASE_URL + url,
                        "date": None,
                        "date_str": ""
                    }
                    announcements.append(announcement)
        
        return announcements

    def _click_next_page(self) -> bool:
        """
        點擊下一頁按鈕
        
        Returns:
            True 如果成功點擊下一頁，False 如果沒有下一頁
        """
        try:
            # 尋找下一頁按鈕 (通常是 > 或 >> 或 "下一頁")
            next_selectors = [
                "a.next",
                "a[title='下一頁']",
                "a[title='Next']",
                "li.next a",
                "a:contains('>')",
            ]
            
            for selector in next_selectors:
                try:
                    next_btn = self.driver.find_element(By.CSS_SELECTOR, selector)
                    if next_btn.is_displayed() and next_btn.is_enabled():
                        next_btn.click()
                        time.sleep(1)  # 等待頁面更新
                        return True
                except:
                    continue
            
            # 嘗試用 XPath 找 ">" 按鈕
            try:
                next_btn = self.driver.find_element(
                    By.XPATH, 
                    "//a[contains(text(), '>') and not(contains(text(), '>>'))]"
                )
                if next_btn.is_displayed() and next_btn.is_enabled():
                    # 檢查是否為最後一頁（按鈕可能被禁用）
                    parent_class = next_btn.find_element(By.XPATH, "..").get_attribute("class")
                    if "disabled" not in parent_class and "active" not in parent_class:
                        next_btn.click()
                        time.sleep(1)
                        return True
            except:
                pass
            
            return False
            
        except Exception as e:
            print(f"點擊下一頁時發生錯誤: {e}")
            return False

    def _click_category_tab(self, category: str) -> bool:
        """點擊指定的公告類別 tab"""
        if category not in self.CATEGORIES:
            print(f"未知的類別: {category}")
            return False
        
        tab_id = self.CATEGORIES[category]
        try:
            tab = self.wait.until(
                EC.element_to_be_clickable((By.CSS_SELECTOR, f"a[href='#{tab_id}']"))
            )
            tab.click()
            time.sleep(1)
            return True
        except Exception as e:
            print(f"點擊類別 tab 時發生錯誤: {e}")
            return False

    def search(
        self,
        keyword: str,
        oldest_date: Optional[str] = None,
        category: str = "訊息公告",
        max_pages: int = 10
    ) -> list[dict]:
        """
        搜尋公告
        
        Args:
            keyword: 搜尋關鍵字（支援 substring）
            oldest_date: 最舊日期（格式：YYYY-MM-DD），只搜尋 >= 此日期的公告
            category: 公告類別
            max_pages: 最多搜尋幾頁
            
        Returns:
            符合條件的公告列表
        """
        # 解析最舊日期
        oldest_dt = None
        if oldest_date:
            oldest_dt = self._parse_date(oldest_date)
            if not oldest_dt:
                print(f"警告: 無法解析日期 '{oldest_date}'，將忽略日期過濾")
        
        results = []
        seen_urls = set()  # 避免重複
        
        try:
            # 開啟首頁
            print(f"正在開啟 NTUB 網站...")
            self.driver.get(self.BASE_URL)
            time.sleep(2)
            
            # 點擊指定類別
            print(f"正在選擇類別: {category}")
            if not self._click_category_tab(category):
                print(f"無法選擇類別 {category}，使用預設類別")
            
            page = 1
            stop_scraping = False
            
            while page <= max_pages and not stop_scraping:
                print(f"正在搜尋第 {page} 頁...")
                
                # 提取當前頁面的公告
                announcements = self._extract_announcements_from_page()
                
                if not announcements:
                    print("此頁面沒有找到公告")
                    break
                
                for ann in announcements:
                    # 避免重複
                    if ann["url"] in seen_urls:
                        continue
                    seen_urls.add(ann["url"])
                    
                    # 日期過濾
                    if oldest_dt and ann["date"]:
                        if ann["date"] < oldest_dt:
                            print(f"已達到最舊日期限制 ({oldest_date})，停止搜尋")
                            stop_scraping = True
                            break
                    
                    # 關鍵字搜尋（substring 模式，不區分大小寫）
                    if keyword.lower() in ann["title"].lower():
                        results.append(ann)
                        print(f"  找到: {ann['title'][:50]}...")
                
                if stop_scraping:
                    break
                
                # 嘗試點擊下一頁
                if not self._click_next_page():
                    print("已到達最後一頁")
                    break
                
                page += 1
            
            print(f"\n搜尋完成！共找到 {len(results)} 筆符合條件的公告")
            return results
            
        except Exception as e:
            print(f"搜尋時發生錯誤: {e}")
            return results

    def close(self):
        """關閉瀏覽器"""
        if self.driver:
            self.driver.quit()


def main():
    parser = argparse.ArgumentParser(
        description="NTUB 訊息公告爬蟲 - 搜尋國立臺北商業大學公告",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
範例:
  python ntub_scraper.py --keyword 招生
  python ntub_scraper.py --keyword 公告 --oldest-date 2026-01-01
  python ntub_scraper.py --keyword 課程 --category 推廣教育
  python ntub_scraper.py --keyword 研討會 --oldest-date 2025-09-01 --no-headless
        """
    )
    
    parser.add_argument(
        "--keyword", "-k",
        required=True,
        help="搜尋關鍵字（支援 substring 搜尋）"
    )
    
    parser.add_argument(
        "--oldest-date", "-d",
        help="最舊日期（格式: YYYY-MM-DD），只搜尋 >= 此日期的公告"
    )
    
    parser.add_argument(
        "--category", "-c",
        default="訊息公告",
        choices=list(NTUBScraper.CATEGORIES.keys()),
        help="公告類別（預設: 訊息公告）"
    )
    
    parser.add_argument(
        "--max-pages", "-m",
        type=int,
        default=10,
        help="最多搜尋幾頁（預設: 10）"
    )
    
    parser.add_argument(
        "--no-headless",
        action="store_true",
        help="顯示瀏覽器視窗（除錯用）"
    )
    
    args = parser.parse_args()
    
    print("=" * 60)
    print("NTUB 訊息公告爬蟲")
    print("=" * 60)
    print(f"搜尋關鍵字: {args.keyword}")
    print(f"公告類別: {args.category}")
    if args.oldest_date:
        print(f"最舊日期: {args.oldest_date}")
    print(f"最多搜尋頁數: {args.max_pages}")
    print("=" * 60)
    
    scraper = NTUBScraper(headless=not args.no_headless)
    
    try:
        results = scraper.search(
            keyword=args.keyword,
            oldest_date=args.oldest_date,
            category=args.category,
            max_pages=args.max_pages
        )
        
        if results:
            print("\n" + "=" * 60)
            print("搜尋結果:")
            print("=" * 60)
            for i, ann in enumerate(results, 1):
                print(f"\n[{i}] {ann['title']}")
                if ann["date_str"]:
                    print(f"    日期: {ann['date_str']}")
                print(f"    連結: {ann['url']}")
        else:
            print("\n未找到符合條件的公告")
            
    finally:
        scraper.close()


if __name__ == "__main__":
    main()
