#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
IP分类模块 - CDN识别
"""

from typing import List


class IPClassifier:
    """IP分类器"""

    def __init__(self):
        # 不再需要加载CDN IP段
        pass
    
    def classify_ip(self, ip: str, attribution: str = None, error_type: str = '') -> dict:
        """
        分类IP地址

        Args:
            ip: IP地址字符串
            attribution: IP归属信息（可选）
            error_type: 错误类型（可选）

        Returns:
            包含分类信息的字典
        """
        # 根据IP归属信息判断IP类型
        # 当IP归属为空时，标记为非CDN IP
        # 当IP归属不为空时，标记为CDN IP
        is_cdn = False
        cdn_provider = None

        if attribution and attribution.strip():
            # IP归属不为空，标记为CDN IP
            is_cdn = True

            # 定义云服务商列表，用于提取具体的CDN提供商
            cloud_providers = [
                '阿里云', '腾讯云', '百度云', '金山云', '华为云', '京东云',
                '网易云', '七牛云', '又拍云', 'Cloudflare', 'Akamai', 'AWS', 'Azure'
            ]

            # 检查归属信息是否包含云服务商名称
            for provider in cloud_providers:
                if provider in attribution:
                    cdn_provider = f"{provider}CDN"
                    break

            # 如果没有匹配到具体的云服务商，使用归属信息作为提供商
            if not cdn_provider:
                cdn_provider = f"{attribution}CDN"

        result = {
            'ip': ip,
            'is_cdn': is_cdn,
            'cdn_provider': cdn_provider,
            'category': 'CDN' if is_cdn else '非CDN',
            'suggestion': '',
            'error_type': error_type
        }

        # 根据错误类型生成建议
        if error_type == 'ping_unavailable':
            result['suggestion'] = 'Ping监控数据包全部丢弃，建议检查网络连通性和防火墙设置'
        elif error_type == 'response_timeout':
            result['suggestion'] = '响应时间过长（>5000ms），建议优化服务器性能或检查网络延迟'
        elif is_cdn:
            result['suggestion'] = f'优先找CDN同学解决（{cdn_provider}）'
        else:
            result['suggestion'] = '找监控宝同学解决'

        return result
    
    def get_cdn_summary(self, ip: str) -> str:
        """
        获取CDN分类的简要说明
        
        Args:
            ip: IP地址字符串
            
        Returns:
            分类说明字符串
        """
        classification = self.classify_ip(ip)
        
        if classification['is_cdn']:
            return f"CDN IP ({classification['cdn_provider']}): {classification['suggestion']}"
        else:
            return f"非CDN IP: {classification['suggestion']}"
    
    def batch_classify_ips(self, ips: List[str], attribution_map: dict = None, error_types: dict = None) -> List[dict]:
        """
        批量分类IP地址

        Args:
            ips: IP地址列表
            attribution_map: IP归属信息映射字典（可选）
            error_types: 错误类型映射字典（可选）

        Returns:
            分类结果列表
        """
        results = []
        for ip in ips:
            attribution = None
            error_type = ''

            if attribution_map and ip in attribution_map:
                attribution = attribution_map[ip].get('attribution', '')

            if error_types and ip in error_types:
                error_type = error_types[ip]

            result = self.classify_ip(ip, attribution, error_type)
            results.append(result)
        return results
    
    def get_cdn_statistics(self, ips: List[str], attribution_map: dict = None) -> dict:
        """
        获取CDN统计信息

        Args:
            ips: IP地址列表
            attribution_map: IP归属信息映射字典（可选）

        Returns:
            统计信息字典
        """
        classifications = self.batch_classify_ips(ips, attribution_map)
        
        cdn_count = sum(1 for c in classifications if c['is_cdn'])
        non_cdn_count = len(classifications) - cdn_count
        
        cdn_providers = {}
        for classification in classifications:
            if classification['is_cdn']:
                provider = classification['cdn_provider']
                cdn_providers[provider] = cdn_providers.get(provider, 0) + 1
        
        return {
            'total_ips': len(classifications),
            'cdn_ips': cdn_count,
            'non_cdn_ips': non_cdn_count,
            'cdn_providers': cdn_providers,
            'cdn_percentage': (cdn_count / len(classifications) * 100) if classifications else 0
        }