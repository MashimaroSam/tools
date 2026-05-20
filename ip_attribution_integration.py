#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
IP归属信息查询模块 - 与监控宝项目联动版
自动使用检查到的不可用监测点的响应服务器IP进行查询
仅支持 Cookie 认证
"""

import requests
import json
import time
from typing import List, Dict, Optional


class IPAttributionIntegration:
    """IP归属信息查询集成类 - 与监控宝项目联动"""

    def __init__(self, cookie: str = None):
        """
        初始化IP归属信息查询

        Args:
            cookie: 认证Cookie（必需）
        """
        self.api_url = "https://cloud.mioffice.cn/next/api/cdn-fusion-service/production/v1/tools/ip"

        if cookie:
            self.cookie = cookie
            print("使用提供的Cookie进行IP查询")
        else:
            import os
            cookie_from_env = os.getenv('IP_QUERY_COOKIE')

            if cookie_from_env:
                self.cookie = cookie_from_env
                print("从环境变量 IP_QUERY_COOKIE 获取到cookie")
            else:
                print("警告: 未提供Cookie，IP归属查询可能失败")
                self.cookie = None

        self.session = requests.Session()

        if hasattr(self, 'cookie') and self.cookie:
            self.session.headers.update({
                'Content-Type': 'application/json',
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
                'Accept': 'application/json, text/plain, */*',
                'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
                'Referer': 'https://cloud.mioffice.cn/',
                'Cookie': self.cookie,
                'X-Requested-With': 'XMLHttpRequest'
            })
    
    def query_ip_attribution_from_monitor_points(self, monitor_points: List[Dict]) -> Dict[str, Dict]:
        """
        从监测点数据中提取IP地址并查询归属信息
        
        Args:
            monitor_points: 监测点数据列表，每个监测点应包含'响应服务器IP'字段
            
        Returns:
            IP归属信息字典
        """
        # 提取所有响应服务器IP
        ips = []
        for point in monitor_points:
            ip = point.get('响应服务器IP')
            if ip and ip not in ips:
                ips.append(ip)
        
        if not ips:
            print("未找到有效的响应服务器IP")
            return {}
        
        print(f"从 {len(monitor_points)} 个监测点中提取到 {len(ips)} 个唯一IP地址")
        return self.query_ip_attribution(ips)
    
    def query_ip_attribution(self, ips: List[str]) -> Dict[str, Dict]:
        """
        查询IP归属信息

        Args:
            ips: IP地址列表

        Returns:
            IP归属信息字典
        """
        if not ips:
            return {}

        if not self.cookie:
            print("错误: 未提供Cookie，无法查询IP归属信息")
            return {}

        # 构建请求负载
        payload = {"ips": ips}

        try:
            print(f"查询IP归属信息: {ips}")
            print(f"请求URL: {self.api_url}")
            print(f"Cookie: {self.cookie[:50]}...")

            # 发送POST请求
            response = self.session.post(
                self.api_url,
                data=json.dumps(payload, ensure_ascii=False).encode('utf-8'),
                timeout=30
            )

            print(f"响应状态码: {response.status_code}")
            
            if response.status_code != 200:
                print(f"API请求失败: {response.status_code}")
                print(f"响应内容: {response.text[:200]}...")
                return {}
            
            # 解析响应
            try:
                result = response.json()
                print(f"API响应码: {result.get('code')}, 消息: {result.get('msg')}")
                
                if result.get('code') != 0:
                    print(f"API返回错误: {result.get('msg', '未知错误')}")
                    return {}
                
                # 提取IP归属信息
                data = result.get('data', [])
                attribution_map = {}
                
                for item in data:
                    ip = item.get('ip')
                    if ip:
                        attribution_map[ip] = {
                            'attribution': item.get('attribution', ''),
                            'city': item.get('city', ''),
                            'country': item.get('country', ''),
                            'isp': item.get('isp', ''),
                            'province': item.get('province', '')
                        }
                
                print(f"成功获取 {len(attribution_map)} 个IP的归属信息")
                return attribution_map
                
            except json.JSONDecodeError:
                print(f"响应内容不是有效的JSON: {response.text[:200]}...")
                return {}
            
        except requests.exceptions.RequestException as e:
            print(f"网络请求错误: {e}")
            return {}
        except Exception as e:
            print(f"查询过程中出现错误: {e}")
            return {}
    
    def enhance_monitor_points_with_attribution(self, monitor_points: List[Dict]) -> List[Dict]:
        """
        为监测点数据添加IP归属信息
        
        Args:
            monitor_points: 监测点数据列表
            
        Returns:
            添加了IP归属信息的监测点数据列表
        """
        # 查询IP归属信息
        attribution_map = self.query_ip_attribution_from_monitor_points(monitor_points)
        
        # 为每个监测点添加归属信息
        enhanced_points = []
        for point in monitor_points:
            enhanced_point = point.copy()
            ip = point.get('响应服务器IP')
            
            if ip and ip in attribution_map:
                enhanced_point['ip_attribution'] = attribution_map[ip]
                print(f"监测点 '{point.get('name', '未知')}' 的IP {ip} 归属: {attribution_map[ip].get('attribution', '未知')}")
            else:
                enhanced_point['ip_attribution'] = {
                    'attribution': '未知',
                    'city': '未知',
                    'country': '未知',
                    'isp': '未知',
                    'province': '未知'
                }
                print(f"监测点 '{point.get('name', '未知')}' 的IP {ip} 未获取到归属信息")
            
            enhanced_points.append(enhanced_point)
        
        return enhanced_points


def main():
    """主函数 - 示例用法"""
    import sys

    # 解析命令行参数
    cookie = None
    if len(sys.argv) > 1:
        for i, arg in enumerate(sys.argv[1:]):
            if arg == "--cookie" and i + 1 < len(sys.argv) - 1:
                cookie = sys.argv[i + 2]

    # 示例监测点数据
    sample_monitor_points = [
        {
            'name': '天津市移动',
            'result': '不可用',
            'status': '无法连接服务器',
            '客户端IP': '117.131.199.235',
            '响应服务器IP': '111.132.38.18'
        },
        {
            'name': '测试监测点',
            'result': '不可用',
            'status': '连接超时',
            '客户端IP': '117.131.199.236',
            '响应服务器IP': '218.92.226.8'
        }
    ]

    # 创建查询实例
    if not cookie:
        print("请提供Cookie: --cookie <your_cookie>")
        return

    print(f"使用Cookie: {cookie[:50]}...")
    query = IPAttributionIntegration(cookie=cookie)

    # 为监测点添加IP归属信息
    enhanced_points = query.enhance_monitor_points_with_attribution(sample_monitor_points)

    # 打印结果
    print("\n" + "=" * 60)
    print("增强后的监测点数据:")
    print("=" * 60)

    for point in enhanced_points:
        print(f"\n监测点: {point.get('name', '未知')}")
        print(f"  响应服务器IP: {point.get('响应服务器IP', '未知')}")
        print(f"  IP归属: {point.get('ip_attribution', {}).get('attribution', '未知')}")
        print(f"  城市: {point.get('ip_attribution', {}).get('city', '未知')}")
        print(f"  运营商: {point.get('ip_attribution', {}).get('isp', '未知')}")


if __name__ == "__main__":
    main()