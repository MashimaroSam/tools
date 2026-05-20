#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
登录处理模块 - 基于selenium_login_chinese_fixed.py优化
"""

import time
import json
import os
from datetime import datetime
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager
from config import MONITORING_CONFIG, TIMEOUT_CONFIG


class LoginHandler:
    """登录处理器"""
    
    def __init__(self, headless=True):
        self.headless = headless
        self.driver = None
        self.login_info = None
        
    def setup_driver(self):
        """设置浏览器驱动"""
        chrome_options = Options()

        if self.headless:
            chrome_options.add_argument('--headless=new')  # 使用新的headless模式
            chrome_options.add_argument('--window-size=1920,1080')
        else:
            chrome_options.add_argument('--start-maximized')

        # 添加必要的参数
        chrome_options.add_argument('--no-sandbox')
        chrome_options.add_argument('--disable-dev-shm-usage')
        chrome_options.add_argument('--disable-gpu')
        chrome_options.add_argument('--lang=zh-CN')
        chrome_options.add_argument('--disable-blink-features=AutomationControlled')

        # 添加Windows特定参数
        chrome_options.add_argument('--disable-features=VizDisplayCompositor')

        # 设置首选项
        chrome_options.add_experimental_option('prefs', {
            'intl.accept_languages': 'zh-CN,zh;q=0.9,en;q=0.8',
            'profile.default_content_setting_values.fonts': 1,
            'profile.managed_default_content_settings.fonts': 1,
        })
        
        # 优先使用已安装的ChromeDriver
        chromedriver_paths = [
            '/usr/local/bin/chromedriver',
            '/usr/bin/chromedriver',
        ]
        
        service = None
        for path in chromedriver_paths:
            if os.path.exists(path):
                service = Service(path)
                break
        
        # 如果找不到，使用ChromeDriverManager自动下载
        if not service:
            try:
                service = Service(ChromeDriverManager().install())
            except Exception as e:
                service = Service()

        try:
            self.driver = webdriver.Chrome(service=service, options=chrome_options)
        except Exception as e:
            # 尝试使用更简单的配置
            chrome_options.add_argument('--no-sandbox')
            chrome_options.add_argument('--disable-dev-shm-usage')
            chrome_options.add_argument('--disable-gpu')

            # 移除可能导致冲突的选项
            chrome_options.add_argument('--headless=new')

            try:
                self.driver = webdriver.Chrome(service=service, options=chrome_options)
            except Exception as e2:
                raise
        
        # 设置页面编码
        self.driver.execute_script("document.charset = 'UTF-8';")
        
    def login(self, username: str, password: str) -> bool:
        """执行登录操作"""
        if not self.driver:
            self.setup_driver()
        
        try:
            self.driver.get(MONITORING_CONFIG["login_url"])
            time.sleep(3)

            # 等待页面元素加载
            wait = WebDriverWait(self.driver, TIMEOUT_CONFIG["element_wait"])

            # 查找用户名输入框
            username_input = wait.until(
                EC.presence_of_element_located((By.CSS_SELECTOR, "input[placeholder*='用户名'], input[placeholder*='邮箱'], input[placeholder*='账号'], input[name='username'], input[name='userName'], input[type='text']"))
            )

            # 查找密码输入框
            password_input = wait.until(
                EC.presence_of_element_located((By.CSS_SELECTOR, "input[placeholder*='密码'], input[name='password'], input[type='password']"))
            )

            # 查找登录按钮
            login_button = wait.until(
                EC.element_to_be_clickable((By.CSS_SELECTOR, "button[type='submit'], button.el-button--primary, button[type='button']"))
            )

            # 输入凭据
            username_input.clear()
            username_input.send_keys(username)

            password_input.clear()
            password_input.send_keys(password)

            # 点击登录
            login_button.click()

            # 等待登录完成
            time.sleep(TIMEOUT_CONFIG["login_wait"])

            # 检查登录状态
            current_url = self.driver.current_url

            # 获取登录信息
            self.login_info = self._get_login_info()

            if self.login_info and 'token' in self.login_info:
                return True
            else:
                return False

        except Exception as e:
            return False
    
    def _get_login_info(self) -> dict:
        """获取登录信息"""
        try:
            # 获取localStorage
            local_storage = self.driver.execute_script("""
                var storage = {};
                for (var i = 0; i < localStorage.length; i++) {
                    var key = localStorage.key(i);
                    storage[key] = localStorage.getItem(key);
                }
                return storage;
            """)
            
            # 获取cookies
            cookies = self.driver.get_cookies()
            
            # 查找token
            token = None
            token_keys = ['token', 'access_token', 'auth_token', 'jwt_token']
            
            for key in token_keys:
                if key in local_storage:
                    token = local_storage[key]
                    break
            
            if not token:
                for cookie in cookies:
                    if 'token' in cookie['name'].lower():
                        token = cookie['value']
                        break
            
            return {
                'token': token,
                'cookies': cookies,
                'local_storage': local_storage,
                'timestamp': datetime.now().isoformat()
            }
            
        except Exception as e:
            return {}

    def navigate_to_url(self, url: str) -> bool:
        """导航到指定URL"""
        if not self.driver:
            return False

        try:
            self.driver.get(url)
            time.sleep(5)  # 等待页面加载

            # 检查是否需要重新登录
            current_url = self.driver.current_url
            if '/login' in current_url:
                return False

            return True

        except Exception as e:
            return False
    
    def get_page_source(self) -> str:
        """获取页面源码"""
        if self.driver:
            return self.driver.page_source
        return ""
    
    def get_current_url(self) -> str:
        """获取当前URL"""
        if self.driver:
            return self.driver.current_url
        return ""
    
    def screenshot(self, filename: str) -> bool:
        """截图保存"""
        if self.driver:
            try:
                self.driver.save_screenshot(filename)
                return True
            except Exception as e:
                return False
        return False

    def close(self):
        """关闭浏览器"""
        if self.driver:
            self.driver.quit()
            self.driver = None
    
    def __enter__(self):
        """上下文管理器入口"""
        self.setup_driver()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """上下文管理器出口"""
        self.close()