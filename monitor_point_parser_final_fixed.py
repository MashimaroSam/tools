"""
监测点解析器改进版 - 增强错误处理和日志记录
"""

import re
import time
import os
from typing import List, Dict, Optional
from urllib.parse import urljoin
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

class MonitorPointParserImproved:
    """监测点解析器改进版 - 增强错误处理和日志记录"""

    def __init__(self, driver, base_url: str):
        self.driver = driver
        self.base_url = base_url
        self.header_keywords = ['ID', '监测点名称', '结果', '状态', 'RES', 'DNS', 'TCP', 'FB', 'DS', 'IP']
        self.debug_info = []  # 用于存储调试信息

    def log_debug(self, message: str):
        """记录调试信息"""
        timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
        self.debug_info.append(f"[{timestamp}] {message}")
        print(f"[DEBUG] {message}")

    def get_debug_info(self) -> List[str]:
        """获取调试信息"""
        return self.debug_info

    def get_unavailable_monitor_points(self) -> List[Dict[str, str]]:
        """
        获取不可用的监测点列表（改进版）

        Returns:
            监测点信息列表
        """
        self.log_debug("开始获取不可用监测点")

        # 第一步：先在当前页面（全部数据）查找响应时间>5000ms的监测点
        self.log_debug("第一步：在全部数据中查找响应时间>5000ms的监测点")
        slow_response_points = self._extract_unavailable_from_current_page()
        self.log_debug(f"找到 {len(slow_response_points)} 个响应时间>5000ms的监测点")

        # 第二步：点击"不可用"筛选按钮
        self.log_debug("第二步：点击不可用筛选按钮")
        filter_clicked = self._click_unavailable_filter_final()
        self.log_debug(f"筛选按钮点击结果: {filter_clicked}")

        unavailable_points = []
        if filter_clicked:
            self._wait_for_page_load()
            self.log_debug("页面加载完成，开始提取不可用监测点")
            # 点击筛选按钮后，提取不可用监测点
            unavailable_points = self._extract_unavailable_from_current_page()
            self.log_debug(f"提取到 {len(unavailable_points)} 个不可用监测点")
        else:
            self.log_debug("无法点击筛选按钮，使用备用方案")

        # 合并结果：响应时间>5000ms的 + 不可用的
        all_points = slow_response_points + unavailable_points
        # 去重
        seen = set()
        unique_points = []
        for p in all_points:
            key = p.get('name', '')
            if key and key not in seen:
                seen.add(key)
                unique_points.append(p)

        self.log_debug(f"总共找到 {len(unique_points)} 个监测点（去重后）")
        return unique_points

    def _is_unavailable_monitor_point(self, point: dict) -> bool:
        """检查监测点是否为不可用（包括响应时间>5000的情况）"""
        result = point.get('result', '')
        status = point.get('status', '')
        response_time = point.get('响应时长', '')

        # 检查常规不可用状态
        if result in ['不可用', '异常', '失败', '宕机'] or status in ['不可用', '异常', '失败', '宕机']:
            return True

        # 检查响应时间是否超过5000ms（仅当结果不是明确可用时）
        if response_time and result not in ['可用', '正常']:
            try:
                response_time_float = float(response_time)
                if response_time_float > 5000:
                    return True
            except ValueError:
                pass

        return False

    def _click_unavailable_filter_final(self) -> bool:
        """点击不可用筛选按钮（改进版）"""
        self.log_debug("尝试点击不可用筛选按钮")

        selectors = [
            "//button[contains(text(), '不可用')]",
            "//a[contains(text(), '不可用')]",
            "//span[contains(text(), '不可用')]/ancestor::button",
            "//span[contains(text(), '不可用')]/ancestor::a",
            "//div[contains(text(), '不可用')]/ancestor::button",
            "//div[contains(text(), '不可用')]/ancestor::a",

            "//*[contains(@class, 'button') and contains(text(), '不可用')]",
            "//*[contains(@class, 'btn') and contains(text(), '不可用')]",

            "//*[contains(@class, 'unavailable')]",
            "//*[contains(@class, 'filter') and contains(text(), '不可用')]",

            "//*[@data-filter='unavailable']",
            "//*[@data-status='unavailable']",

            "//*[contains(text(), '不可用')]",
        ]

        for i, selector in enumerate(selectors):
            self.log_debug(f"尝试选择器 {i+1}: {selector}")
            try:
                elements = self.driver.find_elements(By.XPATH, selector)
                self.log_debug(f"找到 {len(elements)} 个元素")

                if elements:
                    for j, element in enumerate(elements):
                        try:
                            tag_name = element.tag_name
                            element_text = element.text[:50] if element.text else ""
                            element_class = element.get_attribute('class') or ""

                            self.log_debug(f"尝试点击元素 {j+1}: 标签={tag_name}, 文本='{element_text}', 类='{element_class}'")
                            element.click()
                            self.log_debug("筛选按钮点击成功")
                            return True
                        except Exception as e:
                            self.log_debug(f"点击元素 {j+1} 失败: {str(e)}")
                            continue

            except Exception as e:
                self.log_debug(f"选择器 {i+1} 执行失败: {str(e)}")
                continue

        self.log_debug("所有选择器都失败，无法点击不可用筛选按钮")
        return False

    def _extract_unavailable_from_current_page(self) -> List[Dict[str, str]]:
        """从当前页面直接提取不可用监测点（当筛选按钮无法点击时）"""
        self.log_debug("开始从当前页面提取不可用监测点")

        monitor_points = []

        try:
            # 保存原始URL，用于后续重新导航
            original_url = self.driver.current_url
            self.log_debug(f"保存原始URL: {original_url}")

            page_source = self.driver.page_source
            self.log_debug(f"页面源码长度: {len(page_source)}")

            # 查找包含"不可用"标签的表格（右侧的不可用监测点表格）
            # 根据2.png，右侧表格有"全部(147)、可用(145)、不可用(2)"这样的标签
            tables = self.driver.find_elements(By.TAG_NAME, "table")
            if not tables:
                tables = self.driver.find_elements(By.CSS_SELECTOR, ".table, .el-table, [class*='table']")

            self.log_debug(f"找到 {len(tables)} 个表格")

            # 找到包含完整信息的表格2（包含RES列）
            target_table = None
            for table in tables:
                try:
                    table_html = table.get_attribute('outerHTML')
                    if table_html:
                        # 表格2的特征：包含RES列（响应时间）
                        # 表格1的特征：只有"所属地区"但没有"RES"
                        has_res = 'RES' in table_html
                        has_result = '结果' in table_html
                        has_status = '状态' in table_html
                        
                        # 优先选择包含RES、结果、状态的表格（表格2）
                        if has_res and has_result and has_status:
                            target_table = table
                            self.log_debug("找到表格2（包含RES、结果、状态列）")
                            break
                        # 如果没有找到包含RES的表格，找包含结果和状态的
                        elif has_result and has_status:
                            target_table = table
                            self.log_debug("找到包含结果和状态的表格")
                            break
                except:
                    continue
            
            # 输出找到的表格信息用于调试
            if target_table:
                try:
                    target_html = target_table.get_attribute('outerHTML')
                    self.log_debug(f"目标表格HTML前200字符: {target_html[:200]}")
                except:
                    pass

            # 如果找到目标表格，在表格2内查找
            if target_table:
                self.log_debug("在表格2中查找监测点（全部数据）")
                try:
                    # 直接获取表格2中的所有行，不需要点击"不可用"筛选
                    all_rows_in_table2 = target_table.find_elements(By.XPATH, ".//tr")
                    self.log_debug(f"表格2共有 {len(all_rows_in_table2)} 行")

# 优先查找响应时间>5000ms的监测点，直接处理并解析
                    for row_element in all_rows_in_table2:
                        try:
                            row_text = row_element.text
                            row_html = row_element.get_attribute('outerHTML')

                            # 跳过标题行
                            if self._is_header_row_strict(row_text, row_html, 0):
                                continue

                            # 检查响应时间是否>5000ms
                            if self._is_slow_monitor_row(row_text, row_html):
                                response_time = self._extract_response_time_from_row(row_text)
                                self.log_debug('找到响应时间>5000ms的监测点: ' + row_text[:50] + ', 响应时间: ' + str(response_time))
                                
                                # 解析监测点信息
                                monitor_point = self._parse_monitor_row_final(row_element, row_text, row_html)
                                if monitor_point:
                                    monitor_points.append(monitor_point)
                                    monitor_name = monitor_point.get('name', '未知')
                                    self.log_debug('成功解析响应时间过长监测点: ' + monitor_name)
                        except Exception as e:
                            # 忽略stale element错误，继续处理下一行
                            continue

                    # 如果没有找到响应时间>5000ms的，再查找不可用的
                    if not monitor_points:
                        self.log_debug('未找到响应时间>5000ms的监测点，查找不可用的监测点')
                        for row_element in all_rows_in_table2:
                            try:
                                row_text = row_element.text
                                row_html = row_element.get_attribute('outerHTML')

                                # 跳过标题行
                                if self._is_header_row_strict(row_text, row_html, 0):
                                    continue

                                # 检查是否是不可用
                                if self._is_unavailable_row(row_text, row_html):
                                    # 解析监测点信息
                                    monitor_point = self._parse_monitor_row_final(row_element, row_text, row_html)
                                    if monitor_point:
                                        monitor_points.append(monitor_point)
                                        monitor_name = monitor_point.get('name', '未知')
                                        self.log_debug('成功解析不可用监测点: ' + monitor_name)
                            except Exception as e:
                                # 忽略stale element错误，继续处理下一行
                                continue

                    self.log_debug('从表格2提取到 ' + str(len(monitor_points)) + ' 个监测点')

                    # 如果没有找到响应时间>5000ms的，再查找不可用的
                    if not monitor_points:
                        self.log_debug('未找到响应时间>5000ms的监测点，查找不可用的监测点')
                        for idx, row_element in enumerate(all_rows_in_table2):
                            try:
                                row_text = row_element.text
                                row_html = row_element.get_attribute('outerHTML')

                                # 跳过标题行
                                if self._is_header_row_strict(row_text, row_html, 0):
                                    continue

                                # 检查是否是不可用
                                if self._is_unavailable_row(row_text, row_html):
                                    # 解析监测点信息
                                    monitor_point = self._parse_monitor_row_final(row_element, row_text, row_html)
                                    if monitor_point:
                                        monitor_points.append(monitor_point)
                                        monitor_name = monitor_point.get('name', '未知')
                                        self.log_debug('成功解析不可用监测点: ' + monitor_name)
                            except Exception as e:
                                self.log_debug('处理行时出错: ' + str(e))
                                continue

                    self.log_debug('从表格2提取到 ' + str(len(monitor_points)) + ' 个监测点')
                except Exception as e:
                    self.log_debug('查找表格2时出错: ' + str(e))

                    self.log_debug(f'从表格2提取到 {len(monitor_points)} 个监测点')
                except Exception as e:
                    self.log_debug(f"查找表格2时出错: {str(e)}")

                # 如果从表格2没找到，再从整个页面查找
                if not monitor_points:
                    self.log_debug("从表格2未找到监测点，从整个页面查找")

                    # 滚动到页面底部加载所有行
                    self.log_debug("滚动到页面底部加载所有数据...")
                    last_height = self.driver.execute_script("return document.body.scrollHeight")
                    while True:
                        self.driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
                        time.sleep(2)
                        new_height = self.driver.execute_script("return document.body.scrollHeight")
                        if new_height == last_height:
                            break
                        last_height = new_height
                    self.log_debug("滚动完成")

                    # 截图保存当前页面状态
                    try:
                        import os
                        screenshot_path = "/mnt/c/Users/沈鸿杰/cloudwisemonitor/monitor/debug_page.png"
                        self.driver.save_screenshot(screenshot_path)
                        self.log_debug(f"截图保存到: {screenshot_path}")
                    except Exception as e:
                        self.log_debug(f"截图失败: {str(e)}")

                    try:
                        # 查找所有表格行（tr），然后检查每一行是否包含响应时间>5000ms
                        all_rows = self.driver.find_elements(By.XPATH, "//tr")
                        self.log_debug(f"找到 {len(all_rows)} 个表格行")

                        for row in all_rows:
                            try:
                                row_text = row.text
                                row_html = row.get_attribute('outerHTML')

                                # 输出每一行的文本用于调试
                                self.log_debug(f"行内容: {row_text[:200]}")

                                # 跳过标题行
                                if self._is_header_row_strict(row_text, row_html, 0):
                                    continue

                                # 检查响应时间是否超过5000ms
                                is_slow = self._is_slow_monitor_row(row_text, row_html)
                                response_time = self._extract_response_time_from_row(row_text)
                                self.log_debug(f"响应时间: {response_time}, 是否>5000: {is_slow}")

                                if is_slow:
                                    # 解析监测点信息
                                    monitor_point = self._parse_monitor_row_final(row, row_text, row_html)
                                    if monitor_point:
                                        monitor_points.append(monitor_point)
                                        self.log_debug(f"成功解析响应时间过长监测点: {monitor_point.get('name', '未知')}")
                            except Exception as e:
                                self.log_debug(f"处理行时出错: {str(e)}")
                                continue

                        self.log_debug(f"通过遍历表格行找到 {len(monitor_points)} 个响应时间>5000ms的监测点")
                    except Exception as e:
                        self.log_debug(f"查找表格行时出错: {str(e)}")

                self.log_debug(f"从页面直接提取到 {len(monitor_points)} 个监测点（包括不可用和响应时间过长）")
                return monitor_points

            if target_table:
                self.log_debug("处理目标表格")
                try:
                    # 重新获取表格行，避免stale element问题
                    rows = target_table.find_elements(By.TAG_NAME, "tr")
                    self.log_debug(f"目标表格有 {len(rows)} 行")

                    # 存储需要处理的行索引
                    row_indices_to_process = []
                    for i, row in enumerate(rows):
                        try:
                            row_text = row.text
                            row_html = row.get_attribute('outerHTML')

                            # 跳过标题行
                            if self._is_header_row_strict(row_text, row_html, i):
                                continue

                            if self._is_unavailable_row(row_text, row_html):
                                row_indices_to_process.append(i)
                        except:
                            continue

                    # 判断是查找不可用还是响应时间过长的监测点
                    target_type = "不可用" if row_indices_to_process else "响应时间>5000ms"
                    self.log_debug(f"将查找 {target_type} 监测点")

                    # 如果没有找到不可用监测点，则查找响应时间>5000ms的监测点
                    if not row_indices_to_process:
                        self.log_debug("未找到不可用监测点，开始查找响应时间>5000ms的监测点")
                        for i, row in enumerate(rows):
                            try:
                                row_text = row.text
                                row_html = row.get_attribute('outerHTML')

                                if self._is_header_row_strict(row_text, row_html, i):
                                    continue

                                if self._is_slow_monitor_row(row_text, row_html):
                                    row_indices_to_process.append(i)
                                    self.log_debug(f"找到响应时间>5000ms的监测点，行索引: {i}")
                            except:
                                continue

                        self.log_debug(f"找到 {len(row_indices_to_process)} 个响应时间>5000ms的监测点")
                    else:
                        self.log_debug(f"找到 {len(row_indices_to_process)} 个不可用监测点")

                    # 处理监测点行 - 参考 demo 目录的逻辑
                    self.log_debug(f"需要处理的行索引: {row_indices_to_process}")

                    for idx, i in enumerate(row_indices_to_process):
                        try:
                            # 等待页面稳定
                            time.sleep(2)
                            self._wait_for_page_load()

                            # 检查当前页面状态
                            current_url = self.driver.current_url
                            self.log_debug(f"当前页面URL: {current_url}")

                            # 如果不在任务详情页面，重新导航
                            if "task_details/snapshot" not in current_url:
                                self.log_debug("当前不在任务详情页面，重新导航到原始页面")
                                try:
                                    self.driver.get(original_url)
                                    time.sleep(3)
                                    self._wait_for_page_load()
                                    current_url = self.driver.current_url
                                    self.log_debug(f"重新导航后，当前页面URL: {current_url}")
                                except Exception as e:
                                    self.log_debug(f"重新导航失败: {str(e)}")

                            self.log_debug(f"处理第 {idx+1}/{len(row_indices_to_process)} 个监测点（表格第 {i+1} 行）...")

                            # 每次都重新查找表格，避免使用可能失效的引用
                            tables = self.driver.find_elements(By.TAG_NAME, "table")
                            if not tables:
                                tables = self.driver.find_elements(By.CSS_SELECTOR, ".table, .el-table, [class*='table']")

                            self.log_debug(f"找到 {len(tables)} 个表格")

                            # 重新找到目标表格
                            target_table = None
                            for table in tables:
                                try:
                                    table_html = table.get_attribute('outerHTML')
                                    if table_html and '不可用' in table_html:
                                        target_table = table
                                        self.log_debug("找到包含'不可用'标签的表格")
                                        break
                                except:
                                    continue

                            # 如果没找到，使用第一个表格
                            if not target_table and tables:
                                target_table = tables[0]
                                self.log_debug("未找到包含'不可用'标签的表格，使用第一个表格")

                            if not target_table:
                                self.log_debug(f"无法找到表格，跳过第 {i+1} 行")
                                continue

                            # 重新获取行
                            rows = target_table.find_elements(By.TAG_NAME, "tr")
                            self.log_debug(f"表格有 {len(rows)} 行，需要处理第 {i+1} 行")

                            if i >= len(rows):
                                self.log_debug(f"第 {i+1} 行索引超出范围，跳过")
                                continue

                            row = rows[i]
                            row_text = row.text
                            row_html = row.get_attribute('outerHTML')

                            self.log_debug(f"处理第 {i+1} 行: {row_text[:50]}...")
                            monitor_point = self._parse_monitor_row_final(row, row_text, row_html)
                            if monitor_point:
                                monitor_points.append(monitor_point)
                                if self._is_unavailable_row(row_text, row_html):
                                    self.log_debug(f"成功解析不可用监测点: {monitor_point.get('name', '未知')}")
                                else:
                                    self.log_debug(f"成功解析响应时间过长监测点: {monitor_point.get('name', '未知')}")
                            else:
                                self.log_debug(f"第 {i+1} 行解析失败")

                        except Exception as e:
                            self.log_debug(f"处理第 {i+1} 行时出错: {str(e)}")
                            continue

                except Exception as e:
                    self.log_debug(f"处理目标表格时出错: {str(e)}")

        except Exception as e:
            self.log_debug(f"提取不可用监测点时出错: {str(e)}")

        self.log_debug(f"从当前页面提取到 {len(monitor_points)} 个监测点（包括不可用和响应时间过长）")
        return monitor_points

    def _extract_monitor_points_from_list_final(self) -> List[Dict[str, str]]:
        """从监测点列表页面提取监测点信息（改进版）"""
        self.log_debug("开始从列表页面提取所有监测点")

        monitor_points = []

        try:
            page_source = self.driver.page_source

            tables = self.driver.find_elements(By.TAG_NAME, "table")
            if not tables:
                tables = self.driver.find_elements(By.CSS_SELECTOR, ".table, .el-table, [class*='table']")

            for table in tables:
                try:
                    rows = table.find_elements(By.TAG_NAME, "tr")

                    for i, row in enumerate(rows):
                        try:
                            row_text = row.text
                            row_html = row.get_attribute('outerHTML')

                            if self._is_header_row_strict(row_text, row_html, i):
                                continue

                            # 提取所有监测点，不限于不可用的
                            monitor_point = self._parse_monitor_row_final(row, row_text, row_html)
                            if monitor_point:
                                monitor_points.append(monitor_point)

                        except Exception as e:
                            continue

                except Exception as e:
                    continue

        except Exception as e:
            self.log_debug(f"提取监测点时出错: {str(e)}")

        self.log_debug(f"从列表页面提取到 {len(monitor_points)} 个监测点")
        return monitor_points

    def _is_header_row_strict(self, row_text: str, row_html: str, row_index: int) -> bool:
        """严格的标题行检测 - 仅基于关键词匹配"""
        if not row_text.strip():
            return False

        matched_keywords = sum(1 for keyword in self.header_keywords if keyword in row_text)

        if matched_keywords >= 3:  # 至少匹配3个标题关键词
            return True

        return False

    def _is_unavailable_row(self, row_text: str, row_html: str) -> bool:
        """检查行是否包含不可用状态或响应时间>5000ms"""
        unavailable_indicators = ['不可用', '异常', '失败', 'error', 'fail', 'down']
        for indicator in unavailable_indicators:
            if indicator in row_text:
                return True

        # 检查响应时间是否超过5000ms
        if self._is_slow_monitor_row(row_text, row_html):
            return True

        return False

    def _is_slow_monitor_row(self, row_text: str, row_html: str) -> bool:
        """检查行是否包含响应时间超过5000ms的监测点"""
        response_time = self._extract_response_time_from_row(row_text)
        return response_time > 5000.0

    def _extract_response_time_from_row(self, row_text: str) -> float:
        parts = row_text.split()
        
        # 格式1: 序号 监测点名称 可用 状态码 状态描述 RES DNS TCP FB DS IP
        # 例如: 1 陕西西安电信 可用 200 OK 87.01 0.39 15.59 28.08 2277 42.123.107.42
        # 格式2: 序号 监测点名称 不可用 状态描述 RES DNS TCP FB DS IP
        # 例如: 1 陕西西安电信 不可用 响应时间过长 87.01 0.39 15.59 28.08 2277 42.123.107.42
        
        for i, part in enumerate(parts):
            if part == '可用':
                # 可用：RES是结果后面的第3个字段（跳过状态码200和状态描述OK）
                if i + 3 < len(parts):
                    try:
                        value = float(parts[i + 3])
                        if 0 < value <= 30000:
                            return value
                    except ValueError:
                        pass
            elif part in ['不可用', '异常', '失败']:
                # 不可用：RES是结果后面的第2个字段（跳过状态描述如响应时间过长）
                if i + 2 < len(parts):
                    try:
                        value = float(parts[i + 2])
                        if 0 < value <= 30000:
                            return value
                    except ValueError:
                        pass

        return 0.0

    def _parse_monitor_row_final(self, row_element, row_text: str, row_html: str) -> Optional[Dict[str, str]]:
        """解析单个监测点行（改进版）"""
        try:
            cells = row_element.find_elements(By.TAG_NAME, "td")

            if len(cells) < 2:
                return None

            monitor_name = ""
            result = ""  # 结果列（不可用/可用）
            status = ""  # 状态列
            response_time = ""  # 响应时间列
            ip = ""      # IP列

            # 如果没有找到响应时间，尝试从行文本中提取
            if not response_time:
                extracted_time = self._extract_response_time_from_row(row_text)
                if extracted_time > 0:
                    response_time = str(extracted_time)

            for i, cell in enumerate(cells):
                cell_text = cell.text.strip()
                cell_html = cell.get_attribute('outerHTML')

                if i == 1 and cell_text and not monitor_name:  # 单元格2是监测点名称
                    monitor_name = cell_text
                elif i == 2 and cell_text:  # 单元格3是结果
                    result = cell_text
                elif i == 3 and cell_text:  # 单元格4是状态/响应时间
                    # 检查是否是响应时间（数字）
                    if re.match(r'^\d+(\.\d+)?$', cell_text):
                        response_time = cell_text
                    else:
                        status = cell_text
                elif i == 4 and cell_text:  # 单元格5可能是响应时间或状态
                    if not response_time and re.match(r'^\d+(\.\d+)?$', cell_text):
                        response_time = cell_text
                    elif not status:
                        status = cell_text
                elif i == 5 and cell_text and not response_time:  # 单元格6可能是响应时间
                    if re.match(r'^\d+(\.\d+)?$', cell_text):
                        response_time = cell_text
                elif i == 9 and cell_text:  # 单元格10是IP
                    ip = cell_text

            if not monitor_name:
                monitor_name = self._extract_monitor_name_from_row(row_text, row_html)

            if not result:
                result = self._extract_result_from_row(row_text, row_html)

            if not status:
                status = self._extract_status_from_row(row_text, row_html)

            # 处理IP：去掉方括号（用于IPv6格式）
            def clean_ip(ip_text):
                if ip_text and ip_text.startswith('[') and ip_text.endswith(']'):
                    return ip_text[1:-1]
                return ip_text

            ip = clean_ip(ip)
            response_server_ip = self._extract_ip_from_row(row_text, row_html)
            if not ip:
                ip = response_server_ip

            client_ip = ""  # 监控点IP（客户端IP）
            try:
                arrow_element = self._find_rightmost_arrow_link(row_element)
                if arrow_element:
                    original_window = self.driver.current_window_handle

                    import time
                    import os
                    timestamp = time.strftime("%Y%m%d_%H%M%S")

                    arrow_element.click()
                    time.sleep(3)

                    all_windows = self.driver.window_handles

                    if len(all_windows) > 1:
                        for window in all_windows:
                            if window != original_window:
                                self.driver.switch_to.window(window)
                                break

                        page_source = self.driver.page_source
                        client_ip = self._extract_ip_from_detail_popup(page_source, monitor_name)

                        # 关闭详情窗口
                        self._close_detail_window()

                        # 等待页面稳定
                        time.sleep(3)

                        # 切换回原窗口
                        self.driver.switch_to.window(original_window)

                        # 等待页面加载完成
                        time.sleep(2)

                        # 确保页面完全加载
                        self._wait_for_page_load()
                    else:
                        page_source = self.driver.page_source
                        client_ip = self._extract_ip_from_detail_popup(page_source, monitor_name)

                        # 关闭详情窗口
                        self._close_detail_window()

                        # 增加等待时间，确保页面完全稳定
                        time.sleep(5)

                        # 确保页面完全加载
                        self._wait_for_page_load()

                        # 检查当前页面URL，确保返回到表格页面
                        current_url = self.driver.current_url
                        self.log_debug(f"关闭详情窗口后，当前页面URL: {current_url}")

                        # 等待表格重新出现
                        try:
                            WebDriverWait(self.driver, 10).until(
                                lambda d: len(d.find_elements(By.TAG_NAME, "table")) > 0
                            )
                            self.log_debug("表格已重新出现")
                        except:
                            self.log_debug("等待表格重新出现超时")

                        # 检查当前页面状态，确保在正确的页面
                        if "task_details/snapshot" in current_url:
                            self.log_debug("当前页面在任务详情快照页面，无需额外导航")
                        else:
                            self.log_debug(f"当前页面不在任务详情页面: {current_url}")
                            # 重新导航到原始页面
                            try:
                                self.driver.get(original_url)
                                time.sleep(3)
                                self._wait_for_page_load()
                                new_url = self.driver.current_url
                                self.log_debug(f"重新导航后，当前页面URL: {new_url}")
                            except Exception as e:
                                self.log_debug(f"重新导航失败: {str(e)}")

                        # 等待表格重新出现
                        try:
                            WebDriverWait(self.driver, 10).until(
                                lambda d: len(d.find_elements(By.TAG_NAME, "table")) > 0
                            )
                            self.log_debug("表格已重新出现")
                        except:
                            self.log_debug("等待表格重新出现超时")

            except Exception as e:
                self.log_debug(f"获取监测点 '{monitor_name}' 的客户端IP时出错: {str(e)}")

            monitor_point = {
                'name': monitor_name,
                'result': result,  # 结果：不可用/可用
                'status': status,  # 状态
                '响应时长': response_time,  # 响应时间
                '客户端IP': client_ip,  # 监控点IP（客户端IP）- 从详情页面获取
                '响应服务器IP': ip,     # 响应服务器IP - 从表格中获取
            }

            return monitor_point

        except Exception as e:
            self.log_debug(f"解析监测点行时出错: {str(e)}")
            return None

    def _extract_monitor_name_from_row(self, row_text: str, row_html: str) -> str:
        """从行中提取监测点名称"""
        lines = row_text.strip().split('\n')
        for line in lines:
            line = line.strip()
            if line and len(line) > 1 and not line.isdigit():
                return line
        return "未知监测点"

    def _extract_result_from_row(self, row_text: str, row_html: str) -> str:
        """从行中提取结果（不可用/可用）"""
        if '不可用' in row_text:
            return '不可用'
        elif '可用' in row_text:
            return '可用'
        elif '异常' in row_text:
            return '异常'
        elif '失败' in row_text:
            return '失败'
        return '未知'

    def _extract_status_from_row(self, row_text: str, row_html: str) -> str:
        """从行中提取状态"""
        status_keywords = ['正常', '运行中', '停止', '暂停', '维护中']
        for keyword in status_keywords:
            if keyword in row_text:
                return keyword
        return ''

    def _extract_ip_from_row(self, row_text: str, row_html: str) -> str:
        """从行中提取IP地址（支持IPv4和IPv6）"""
        # 先尝试提取IPv6地址（带方括号的格式）
        ipv6_pattern_bracket = r'\[([0-9a-fA-F:]+)\]'
        ipv6_matches_bracket = re.findall(ipv6_pattern_bracket, row_text)
        if ipv6_matches_bracket:
            # 返回第一个有效的IPv6地址（去掉方括号）
            for ipv6 in ipv6_matches_bracket:
                if self._is_valid_ipv6(ipv6):
                    return ipv6

        # 尝试提取不带方括号的IPv6地址
        ipv6_pattern = r'\b([0-9a-fA-F:]{7,})\b'
        ipv6_matches = re.findall(ipv6_pattern, row_text)
        if ipv6_matches:
            for ipv6 in ipv6_matches:
                if self._is_valid_ipv6(ipv6):
                    return ipv6

        # 提取IPv4地址
        ipv4_pattern = r'\b(?:[0-9]{1,3}\.){3}[0-9]{1,3}\b'
        ip_matches = re.findall(ipv4_pattern, row_text)
        for ip in ip_matches:
            if not self._is_private_ip(ip):
                return ip
        return ""

    def _extract_ip_from_detail_popup(self, page_source: str, monitor_name: str) -> str:
        """从弹出的详情页面提取IP地址（支持IPv4和IPv6）
        
        优先提取监测点名称后括号内的IP（这是真正的客户端IP）
        """
        # 优先提取"监测点：名称 (IP)"格式中的IP
        monitor_ip_patterns = [
            rf'监测点[：:]?\s*{re.escape(monitor_name)}\s*\(([0-9a-fA-F:/\.]+)\)',
            rf'{re.escape(monitor_name)}\s*\(([0-9a-fA-F:/\.]+)\)',
            r'监测点[：:]?\s*[^()]+?\s*\(([0-9a-fA-F:/\.]+)\)',
        ]
        
        for pattern in monitor_ip_patterns:
            matches = re.findall(pattern, page_source)
            for match in matches:
                ip = match.strip()
                if '/' in ip:
                    ip = ip.split('/')[0]
                if ip.startswith('[') and ip.endswith(']'):
                    ip = ip[1:-1]
                if self._is_valid_ipv6(ip):
                    self.log_debug(f"从详情页提取到客户端IP（监测点后括号）: {ip}")
                    return ip
                if self._is_valid_ip(ip):
                    self.log_debug(f"从详情页提取到客户端IP（监测点后括号）: {ip}")
                    return ip
        
        # 尝试提取"客户端IP"字段
        client_ip_patterns = [
            r'客户端IP[:：]\s*\[?([0-9a-fA-F:/\.]+)\]?',
        ]
        
        for pattern in client_ip_patterns:
            matches = re.findall(pattern, page_source)
            for match in matches:
                ip = match.strip()
                if '/' in ip:
                    ip = ip.split('/')[0]
                if ip.startswith('[') and ip.endswith(']'):
                    ip = ip[1:-1]
                if self._is_valid_ipv6(ip):
                    self.log_debug(f"从详情页提取到客户端IP: {ip}")
                    return ip
                if self._is_valid_ip(ip):
                    self.log_debug(f"从详情页提取到客户端IP: {ip}")
                    return ip
        
        # 尝试提取IPv6地址（带方括号的格式）
        ipv6_bracket_patterns = [
            r'IP[:：]\s*\[([0-9a-fA-F:]+)\]',
            r'ip地址[:：]\s*\[([0-9a-fA-F:]+)\]',
            r'服务器IP[:：]\s*\[([0-9a-fA-F:]+)\]',
            r'\[([0-9a-fA-F:]+)\]',
        ]

        for pattern in ipv6_bracket_patterns:
            matches = re.findall(pattern, page_source)
            for match in matches:
                ipv6 = match.strip()
                if self._is_valid_ipv6(ipv6):
                    return ipv6

        # 尝试提取带CIDR后缀的IPv6地址
        ipv6_cidr_patterns = [
            r'IP[:：]\s*([0-9a-fA-F:]+/\d+)',
            r'ip地址[:：]\s*([0-9a-fA-F:]+/\d+)',
            r'\b([0-9a-fA-F:]+/\d+)\b',
        ]

        for pattern in ipv6_cidr_patterns:
            matches = re.findall(pattern, page_source)
            for match in matches:
                if '/' in match:
                    ipv6 = match.split('/')[0]
                    if self._is_valid_ipv6(ipv6):
                        return ipv6

        # 尝试提取不带方括号的IPv6地址
        ipv6_patterns = [
            rf'{re.escape(monitor_name)}\s*\(([0-9a-fA-F:]+)\)',
            r'监测点[:：]?\s*([^\s(]+)\s*\(([0-9a-fA-F:]+)\)',
            r'IP[:：]\s*([0-9a-fA-F:]{7,})',
            r'ip地址[:：]\s*([0-9a-fA-F:]{7,})',
            r'服务器IP[:：]\s*([0-9a-fA-F:]{7,})',
            r'监控点IP[:：]\s*([0-9a-fA-F:]{7,})',
            r'监测点IP[:：]\s*([0-9a-fA-F:]{7,})',
            r'\b([0-9a-fA-F:]{7,})\b',
        ]

        for pattern in ipv6_patterns:
            matches = re.findall(pattern, page_source)
            for match in matches:
                if isinstance(match, tuple):
                    ipv6 = match[-1] if match else None
                    if ipv6 and self._is_valid_ipv6(ipv6):
                        return ipv6
                else:
                    if self._is_valid_ipv6(match):
                        return match

        # 提取IPv4地址
        ip_patterns = [
            rf'{re.escape(monitor_name)}\s*\((\d{{1,3}}\.\d{{1,3}}\.\d{{1,3}}\.\d{{1,3}})\)',
            r'监测点[:：]?\s*([^\s(]+)\s*\((\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})\)',
            r'IP[:：]\s*(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})',
            r'ip地址[:：]\s*(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})',
            r'服务器IP[:：]\s*(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})',
            r'监控点IP[:：]\s*(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})',
            r'监测点IP[:：]\s*(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})',
            r'\b(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})\b',
        ]

        for pattern in ip_patterns:
            matches = re.findall(pattern, page_source)
            for match in matches:
                if isinstance(match, tuple):
                    ip = match[-1] if match else None
                    if ip and self._is_valid_ip(ip):
                        return ip
                else:
                    if self._is_valid_ip(match):
                        return match

        return ""

    def _is_valid_ip(self, ip: str) -> bool:
        """检查是否为有效的公网IP（支持IPv4和IPv6）"""
        if not ip:
            return False

        # 检查是否为IPv6地址
        if ':' in ip:
            return self._is_valid_ipv6(ip)

        # 检查是否为IPv4地址
        parts = ip.split('.')
        if len(parts) != 4:
            return False

        try:
            octets = [int(part) for part in parts]
            if all(0 <= octet <= 255 for octet in octets):
                if not self._is_private_ip(ip):
                    return True
        except:
            pass

        return False

    def _is_valid_ipv6(self, ip: str) -> bool:
        """检查是否为有效的IPv6地址"""
        if not ip:
            return False

        # IPv6地址应包含冒号
        if ':' not in ip:
            return False

        # 检查IPv6地址的基本格式
        # IPv6地址由8组16进制数组成，用冒号分隔
        # 可以包含::表示连续的零
        try:
            # 处理压缩表示（::）
            if '::' in ip:
                parts = ip.split('::')
                if len(parts) > 2:
                    return False  # 只能有一个::

                left_part = parts[0] if parts[0] else ''
                right_part = parts[1] if len(parts) > 1 and parts[1] else ''

                left_groups = left_part.split(':') if left_part else []
                right_groups = right_part.split(':') if right_part else []

                total_groups = len(left_groups) + len(right_groups)
                # 总组数应小于等于8（因为::表示一些零组）
                if total_groups > 8:
                    return False

                # 验证每组是否为有效的16进制数
                all_groups = left_groups + right_groups
                for group in all_groups:
                    if group and not all(c in '0123456789abcdefABCDEF' for c in group):
                        return False
                    if group and int(group, 16) > 0xFFFF:
                        return False
            else:
                # 没有压缩表示，应该有8组
                groups = ip.split(':')
                if len(groups) != 8:
                    return False

                for group in groups:
                    if not group:  # 空组无效
                        return False
                    if not all(c in '0123456789abcdefABCDEF' for c in group):
                        return False
                    if int(group, 16) > 0xFFFF:
                        return False

            return True
        except:
            return False

    def _is_private_ip(self, ip: str) -> bool:
        """检查是否为私有IP（支持IPv4和IPv6）"""
        # 检查是否为IPv6地址
        if ':' in ip:
            # IPv6私有地址范围
            # fc00::/7 - 唯一本地地址 (ULA)
            # fe80::/10 - 链路本地地址
            # ::1 - 回环地址
            try:
                # 处理压缩表示
                if '::' in ip:
                    # 展开压缩的零
                    parts = ip.split('::')
                    left = parts[0].split(':') if parts[0] else []
                    right = parts[1].split(':') if len(parts) > 1 and parts[1] else []

                    # 计算需要填充的零组数
                    missing_groups = 8 - len(left) - len(right)
                    expanded = left + ['0'] * missing_groups + right
                else:
                    expanded = ip.split(':')

                if len(expanded) != 8:
                    return False

                # 转换为16进制数值
                hex_parts = [int(part, 16) for part in expanded]

                # 检查回环地址 ::1
                if all(part == 0 for part in hex_parts[:-1]) and hex_parts[-1] == 1:
                    return True

                # 检查链路本地地址 fe80::/10
                # 前10位是 1111111010
                if hex_parts[0] & 0xFFC0 == 0xFE80:
                    return True

                # 检查唯一本地地址 fc00::/7
                # 前7位是 1111110
                if hex_parts[0] & 0xFE00 == 0xFC00:
                    return True

                return False
            except:
                return False

        # IPv4私有地址检查
        parts = ip.split('.')
        if len(parts) != 4:
            return False

        try:
            octets = [int(part) for part in parts]
            if octets[0] == 10:
                return True
            if octets[0] == 172 and 16 <= octets[1] <= 31:
                return True
            if octets[0] == 192 and octets[1] == 168:
                return True
            if octets[0] == 127:
                return True
            return False
        except:
            return False

    def _wait_for_page_load(self, timeout: int = 10):
        """等待页面加载完成"""
        try:
            WebDriverWait(self.driver, timeout).until(
                lambda driver: driver.execute_script("return document.readyState") == "complete"
            )
            time.sleep(2)
        except:
            pass

    def _has_next_page(self) -> bool:
        """检查是否有下一页"""
        try:
            next_selectors = [
                "//button[contains(text(), '下一页')]",
                "//a[contains(text(), '下一页')]",
                "//*[contains(text(), '下一页') and (self::button or self::a)]",
            ]

            for selector in next_selectors:
                try:
                    elements = self.driver.find_elements(By.XPATH, selector)
                    for element in elements:
                        disabled = element.get_attribute('disabled') or element.get_attribute('aria-disabled')
                        if disabled and disabled.lower() == 'true':
                            return False
                        class_attr = element.get_attribute('class')
                        if class_attr and 'disabled' in class_attr.lower():
                            return False
                        return True
                except:
                    continue
            return False
        except Exception as e:
            return False

    def _click_next_page_final(self) -> bool:
        """点击下一页（改进版）"""
        try:
            next_selectors = [
                "//button[contains(text(), '下一页')]",
                "//a[contains(text(), '下一页')]",
                "//*[contains(text(), '下一页') and (self::button or self::a)]",
            ]

            for selector in next_selectors:
                try:
                    elements = self.driver.find_elements(By.XPATH, selector)
                    for element in elements:
                        disabled = element.get_attribute('disabled') or element.get_attribute('aria-disabled')
                        if disabled and disabled.lower() == 'true':
                            continue
                        class_attr = element.get_attribute('class')
                        if class_attr and 'disabled' in class_attr.lower():
                            continue
                        element.click()
                        return True
                except:
                    continue
            return False
        except Exception as e:
            return False

    def _find_rightmost_arrow_link(self, row_element) -> Optional[object]:
        """
        查找监测点行最右边的蓝色箭头按钮

        Args:
            row_element: 行元素

        Returns:
            最右边的蓝色箭头按钮元素，如果未找到则返回None
        """
        try:
            xpath_selectors = [
                ".//td[last()]//*[contains(@style, 'color: rgb(135, 206, 250)') or contains(@style, 'color:rgb(135, 206, 250)')]",
                ".//td[last()]//*[contains(@style, 'color:') and contains(@style, '206') and contains(@style, '250')]",
                ".//td[last()]//*[contains(@class, 'arrow')]",
                ".//td[last()]//button[contains(@class, 'arrow')]",
                ".//td[last()]//a[contains(@class, 'arrow')]",
                ".//td[last()]//div[contains(@class, 'arrow')]",
                ".//td[last()]//span[contains(@class, 'arrow')]",
                ".//td[last()]//*[contains(@class, 'detail')]",
                ".//td[last()]//*[contains(@title, '详情')]",
                ".//td[last()]//*[contains(text(), '→')]",
                ".//td[last()]//*[contains(text(), '>>')]",
                ".//td[last()]//*[contains(text(), '->')]",
            ]

            arrow_elements = []
            for xpath in xpath_selectors:
                try:
                    elements = row_element.find_elements(By.XPATH, xpath)
                    for element in elements:
                        arrow_elements.append(element)
                except:
                    continue

            if not arrow_elements:
                arrow_indicators = ['->', '→', '>>', '详情', '查看', 'more', 'detail', 'arrow']
                possible_tags = ["a", "button", "div", "span", "i"]

                for tag in possible_tags:
                    elements = row_element.find_elements(By.TAG_NAME, tag)
                    for element in elements:
                        try:
                            element_text = element.text.strip()
                            element_html = element.get_attribute('outerHTML') or ""
                            element_class = element.get_attribute('class') or ""
                            element_style = element.get_attribute('style') or ""

                            is_arrow_element = any(
                                indicator in element_text or
                                indicator in element_html or
                                indicator in element_class
                                for indicator in arrow_indicators
                            )

                            is_blue_style = ('color: rgb(135, 206, 250)' in element_style or
                                           'color:rgb(135, 206, 250)' in element_style or
                                           ('color:' in element_style and '206' in element_style and '250' in element_style))

                            if is_arrow_element or is_blue_style:
                                arrow_elements.append(element)

                        except Exception:
                            continue

            if not arrow_elements:
                return None

            if len(arrow_elements) == 1:
                return arrow_elements[0]

            rightmost_element = arrow_elements[0]
            rightmost_location = self._get_element_horizontal_position(rightmost_element)

            for i, element in enumerate(arrow_elements[1:], 1):
                try:
                    current_location = self._get_element_horizontal_position(element)

                    if current_location > rightmost_location:
                        rightmost_location = current_location
                        rightmost_element = element

                except:
                    continue

            return rightmost_element

        except Exception as e:
            return None

    def _get_element_horizontal_position(self, element) -> int:
        """
        获取元素的水平位置（用于确定最右边的元素）

        Args:
            element: WebDriver元素

        Returns:
            元素的水平位置（left值）
        """
        try:
            script = "return arguments[0].getBoundingClientRect().left;"
            position = self.driver.execute_script(script, element)
            return int(position) if position else 0
        except:
            return 0

    def _close_detail_window(self):
        """关闭详情窗口（根据3.png，关闭按钮在右侧详情区域的右上角）"""
        try:
            # 方法1：查找右侧详情区域的关闭按钮（根据3.png，关闭按钮在右上角）
            try:
                # 查找包含"概览信息"或"连接日志"的区域，然后找右上角的关闭按钮
                detail_selectors = [
                    "//div[contains(@class, 'detail')]//button[contains(@class, 'close')]",
                    "//div[contains(@class, 'detail')]//button[contains(@class, 'Close')]",
                    "//div[contains(@class, 'detail')]//span[contains(@class, 'close')]",
                    "//div[contains(@class, 'detail')]//span[contains(@class, 'Close')]",
                    "//div[contains(@class, 'overview')]//button[contains(@class, 'close')]",
                    "//div[contains(@class, 'log')]//button[contains(@class, 'close')]",
                ]

                for selector in detail_selectors:
                    try:
                        close_button = self.driver.find_element(By.XPATH, selector)
                        if close_button:
                            close_button.click()
                            print("成功关闭详情窗口（方法1）")
                            time.sleep(1)
                            # 截图保存关闭后的状态
                            return True
                    except:
                        continue
            except:
                pass

            # 方法2：查找右上角的关闭按钮（常见的对话框关闭按钮）
            try:
                # 查找右上角的关闭按钮
                close_selectors = [
                    "//button[contains(@class, 'el-dialog__headerbtn')]",
                    "//button[contains(@class, 'dialog-close')]",
                    "//button[contains(@class, 'modal-close')]",
                    "//div[contains(@class, 'el-dialog__header')]//button",
                    "//div[contains(@class, 'dialog__header')]//button",
                    "//div[contains(@class, 'modal__header')]//button",
                    "//button[@aria-label='关闭']",
                    "//button[contains(text(), '关闭')]",
                    "//button[contains(text(), '×')]",
                    "//button[contains(text(), '✕')]",
                    "//span[contains(@class, 'icon-close')]",
                    "//i[contains(@class, 'icon-close')]",
                ]

                for selector in close_selectors:
                    try:
                        close_button = self.driver.find_element(By.XPATH, selector)
                        if close_button:
                            close_button.click()
                            print("成功关闭详情窗口（方法2）")
                            time.sleep(1)
                            return True
                    except:
                        continue
            except:
                pass

            # 方法3：查找包含×符号的元素（根据3.png，关闭按钮是×符号）
            try:
                # 查找所有包含×符号的元素
                close_elements = self.driver.find_elements(By.XPATH, "//*[contains(text(), '×') or contains(text(), '✕')]")

                if close_elements:
                    for element in close_elements:
                        try:
                            # 检查是否是按钮或可点击元素
                            if element.tag_name in ['button', 'span', 'div', 'i']:
                                element.click()
                                print("成功关闭详情窗口（方法3）")
                                time.sleep(1)
                                return True
                        except:
                            continue
            except:
                pass

            # 方法4：点击页面空白区域（模拟点击外部关闭）
            try:
                # 查找页面主体元素并点击
                body_element = self.driver.find_element(By.TAG_NAME, "body")
                body_element.click()
                print("点击页面主体（方法4）")
                time.sleep(1)
                return True
            except:
                pass

            print("未找到关闭按钮")
            return False
        except Exception as e:
            print(f"关闭详情窗口时出错: {e}")
            return False