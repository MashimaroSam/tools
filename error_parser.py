#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
错误信息解析模块
"""

import re
from urllib.parse import urlparse
from typing import Dict, List, Optional
from config import ERROR_KEYWORDS


class ErrorParser:
    """错误信息解析器"""
    
    def __init__(self, page_source: str, current_url: str):
        self.page_source = page_source
        self.current_url = current_url
        
    def extract_monitor_info(self) -> Dict[str, str]:
        """提取监控点信息"""
        info = {
            'monitor_name': '',
            'status': '',
            'ip_address': '',
            'error_details': '',
            'error_time': '',
            'error_type': '',  # 新增：错误类型
            'response_time': '',  # 新增：响应时间
            'client_ip': '',  # 新增：客户端IP
            'server_ip': ''  # 新增：响应服务器IP
        }

        # 提取监控点名称
        info['monitor_name'] = self._extract_monitor_name()

        # 提取状态
        info['status'] = self._extract_status()

        # 提取IP地址
        info['ip_address'] = self._extract_ip_address()

        # 提取错误详情
        info['error_details'] = self._extract_error_details()

        # 提取错误时间
        info['error_time'] = self._extract_error_time()

        # 检测错误类型
        info['error_type'] = self._detect_error_type(info)

        # 提取响应时间（如果存在）
        info['response_time'] = self._extract_response_time()

        # 提取服务器IP（如果存在）
        info['server_ip'] = self._extract_server_ip()

        return info
    
    def _extract_monitor_name(self) -> str:
        """提取监控点名称"""
        # 尝试从页面标题提取
        title_match = re.search(r'<title[^>]*>([^<]*)</title>', self.page_source, re.IGNORECASE)
        if title_match:
            title = title_match.group(1).strip()
            if title and not title.lower().startswith('monitoring'):
                return title
        
        # 尝试从页面内容提取监控点名称
        patterns = [
            r'监控点[:：]\s*([^\n\r<]+)',
            r'任务名称[:：]\s*([^\n\r<]+)',
            r'站点名称[:：]\s*([^\n\r<]+)',
            r'<h[1-6][^>]*>([^<]*)监控点',
            r'class="[^"]*monitor[^"]*"[^>]*>([^<]*)',
        ]
        
        for pattern in patterns:
            match = re.search(pattern, self.page_source, re.IGNORECASE)
            if match:
                name = match.group(1).strip()
                if name:
                    return name
        
        # 从URL提取可能的监控点标识
        url_parts = urlparse(self.current_url)
        if 'monitor' in url_parts.path:
            path_parts = url_parts.path.split('/')
            for part in path_parts:
                if part and part != 'monitor' and part != 'detail':
                    return part
        
        return "未知监控点"
    
    def _extract_status(self) -> str:
        """提取监控状态"""
        status_patterns = [
            r'状态[:：]\s*([^\n\r<]+)',
            r'监控状态[:：]\s*([^\n\r<]+)',
            r'class="[^"]*status[^"]*"[^>]*>([^<]*)',
            r'<span[^>]*class="[^"]*(error|fail|down)[^"]*"[^>]*>([^<]*)',
        ]
        
        for pattern in status_patterns:
            match = re.search(pattern, self.page_source, re.IGNORECASE)
            if match:
                status = match.group(1).strip()
                if status:
                    return status
        
        # 检查页面中是否有错误关键词
        page_text = re.sub(r'<[^>]*>', ' ', self.page_source).lower()
        for keyword in ERROR_KEYWORDS:
            if keyword.lower() in page_text:
                return "异常"
        
        return "未知状态"
    
    def _extract_ip_address(self) -> str:
        """提取IP地址"""
        # IPv4地址模式
        ipv4_pattern = r'\b(?:[0-9]{1,3}\.){3}[0-9]{1,3}\b'
        
        # 在页面中查找IP地址
        ip_matches = re.findall(ipv4_pattern, self.page_source)
        
        # 过滤掉常见的非目标IP
        filtered_ips = []
        for ip in ip_matches:
            # 过滤私有IP和保留IP
            if not self._is_private_ip(ip) and not self._is_reserved_ip(ip):
                filtered_ips.append(ip)
        
        if filtered_ips:
            # 返回第一个找到的公网IP
            return filtered_ips[0]
        
        # 尝试从特定元素中提取IP
        ip_patterns = [
            r'IP地址[:：]\s*([^\n\r<]+)',
            r'服务器IP[:：]\s*([^\n\r<]+)',
            r'目标IP[:：]\s*([^\n\r<]+)',
            r'class="[^"]*ip[^"]*"[^>]*>([^<]*)',
        ]
        
        for pattern in ip_patterns:
            match = re.search(pattern, self.page_source, re.IGNORECASE)
            if match:
                ip = match.group(1).strip()
                if ip and re.match(ipv4_pattern, ip):
                    return ip
        
        return ""
    
    def _extract_error_details(self) -> str:
        """提取错误详情"""
        error_patterns = [
            r'错误信息[:：]\s*([^\n\r<]+)',
            r'详细信息[:：]\s*([^\n\r<]+)',
            r'错误详情[:：]\s*([^\n\r<]+)',
            r'失败原因[:：]\s*([^\n\r<]+)',
            r'class="[^"]*error[^"]*"[^>]*>([^<]*)',
            r'class="[^"]*detail[^"]*"[^>]*>([^<]*)',
        ]
        
        for pattern in error_patterns:
            match = re.search(pattern, self.page_source, re.IGNORECASE)
            if match:
                detail = match.group(1).strip()
                if detail and len(detail) > 5:  # 确保不是空的或太短的文本
                    return detail
        
        # 提取包含错误关键词的段落
        lines = self.page_source.split('\n')
        for line in lines:
            line_lower = line.lower()
            for keyword in ERROR_KEYWORDS:
                if keyword.lower() in line_lower:
                    # 清理HTML标签
                    clean_line = re.sub(r'<[^>]*>', ' ', line)
                    clean_line = re.sub(r'\s+', ' ', clean_line).strip()
                    if clean_line:
                        return clean_line[:200]  # 限制长度
        
        return "未找到详细错误信息"
    
    def _extract_error_time(self) -> str:
        """提取错误时间"""
        time_patterns = [
            r'时间[:：]\s*([^\n\r<]+)',
            r'发生时间[:：]\s*([^\n\r<]+)',
            r'错误时间[:：]\s*([^\n\r<]+)',
            r'(\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2})',
            r'(\d{4}/\d{2}/\d{2}\s+\d{2}:\d{2}:\d{2})',
        ]
        
        for pattern in time_patterns:
            match = re.search(pattern, self.page_source, re.IGNORECASE)
            if match:
                time_str = match.group(1).strip()
                if time_str:
                    return time_str
        
        return ""
    
    def _is_private_ip(self, ip: str) -> bool:
        """检查是否为私有IP"""
        parts = ip.split('.')
        if len(parts) != 4:
            return False
        
        try:
            octets = [int(part) for part in parts]
            
            # 10.0.0.0/8
            if octets[0] == 10:
                return True
            
            # 172.16.0.0/12
            if octets[0] == 172 and 16 <= octets[1] <= 31:
                return True
            
            # 192.168.0.0/16
            if octets[0] == 192 and octets[1] == 168:
                return True
            
            # 127.0.0.0/8 (localhost)
            if octets[0] == 127:
                return True
            
            return False
        except:
            return False
    
    def _is_reserved_ip(self, ip: str) -> bool:
        """检查是否为保留IP"""
        parts = ip.split('.')
        if len(parts) != 4:
            return False

        try:
            octets = [int(part) for part in parts]

            # 0.0.0.0/8
            if octets[0] == 0:
                return True

            # 169.254.0.0/16 (链路本地)
            if octets[0] == 169 and octets[1] == 254:
                return True

            # 224.0.0.0/4 (多播)
            if 224 <= octets[0] <= 239:
                return True

            # 240.0.0.0/4 (保留)
            if 240 <= octets[0] <= 255:
                return True

            return False
        except:
            return False

    def _detect_error_type(self, info: Dict[str, str]) -> str:
        """检测错误类型"""
        page_text = re.sub(r'<[^>]*>', ' ', self.page_source).lower()

        # 检测Ping监控不可用（数据包全部丢弃）
        if '数据包全部丢弃' in page_text or 'packet loss' in page_text or '100%' in page_text:
            return 'ping_unavailable'

        # 检测响应时间过长
        # 首先尝试从页面文本中提取响应时间
        if not info['response_time']:
            # 从页面文本中提取响应时间数值
            response_time_patterns = [
                r'(\d+\.\d+)\s*(ms|毫秒)?',
                r'响应时间[:：]\s*([\d.]+)',
                r'时长[:：]\s*([\d.]+)',
            ]

            for pattern in response_time_patterns:
                match = re.search(pattern, page_text, re.IGNORECASE)
                if match:
                    # 获取第一个捕获组（数字部分）
                    time_str = match.group(1)
                    try:
                        response_time = float(time_str)
                        info['response_time'] = str(response_time)
                        break
                    except ValueError:
                        pass

        # 检查响应时间是否超过5000ms
        if info['response_time']:
            try:
                response_time = float(info['response_time'])
                if response_time > 5000:
                    return 'response_timeout'
            except ValueError:
                pass

        # 检测常规不可用
        if info['status'] in ['不可用', '异常', '失败', '宕机']:
            return 'unavailable'

        return 'unknown'

    def _extract_response_time(self) -> str:
        """提取响应时间"""
        # 从页面文本中提取响应时间数值
        page_text = re.sub(r'<[^>]*>', ' ', self.page_source)

        # 匹配响应时间模式（如：5128.98, 0.48等）
        response_time_patterns = [
            r'响应时间[:：]\s*([\d.]+)',
            r'时长[:：]\s*([\d.]+)',
            r'延迟[:：]\s*([\d.]+)',
            r'(\d+\.\d+)\s*(ms|毫秒)?',
        ]

        for pattern in response_time_patterns:
            match = re.search(pattern, page_text, re.IGNORECASE)
            if match:
                time_str = match.group(1).strip()
                if time_str:
                    return time_str

        return ""

    def _extract_server_ip(self) -> str:
        """提取响应服务器IP"""
        # 从页面文本中提取服务器IP
        page_text = re.sub(r'<[^>]*>', ' ', self.page_source)

        # 匹配IP地址模式
        ipv4_pattern = r'\b(?:[0-9]{1,3}\.){3}[0-9]{1,3}\b'

        # 查找所有IP地址
        ip_matches = re.findall(ipv4_pattern, page_text)

        # 过滤掉私有IP和保留IP
        filtered_ips = []
        for ip in ip_matches:
            if not self._is_private_ip(ip) and not self._is_reserved_ip(ip):
                filtered_ips.append(ip)

        if filtered_ips:
            # 返回最后一个IP（通常是服务器IP）
            return filtered_ips[-1]

        return ""