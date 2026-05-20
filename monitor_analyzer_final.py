#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
监控宝错误分析主程序最终版
"""

import sys
# import json  # 不再需要，因为报告保存为Markdown格式
import getpass
from datetime import datetime
from login_handler import LoginHandler
from error_parser import ErrorParser
from ip_classifier import IPClassifier
from monitor_point_parser_final_fixed import MonitorPointParserImproved as MonitorPointParserFinalFixed
from ip_attribution_integration import IPAttributionIntegration


class MonitorAnalyzerFinal:
    """监控错误分析器最终版"""

    def __init__(self, headless=True, cookie=None):
        self.headless = headless
        self.login_handler = None
        self.ip_classifier = IPClassifier()
        self.monitor_parser = None
        self.ip_attribution = IPAttributionIntegration(cookie=cookie)

    def analyze_error_url(self, error_url: str, username: str = None, password: str = None) -> dict:
        """
        分析监控错误链接 - 筛选不可用监测点并获取详细信息（最终版）

        Args:
            error_url: 监控宝错误链接
            username: 登录用户名（可选，如果未提供会提示输入）
            password: 登录密码（可选，如果未提供会提示输入）

        Returns:
            分析结果字典
        """
        print("=" * 60)
        print("监控宝错误分析工具最终版")
        print("=" * 60)

        # 获取登录凭据
        if not username:
            try:
                username = input("请输入登录邮箱: ").strip()
                if not username:
                    return {"error": "用户名不能为空"}
            except EOFError:
                return {"error": "无法获取登录邮箱，请通过命令行参数提供用户名"}

        if not password:
            try:
                password = getpass.getpass("请输入登录密码: ").strip()
                if not password:
                    return {"error": "密码不能为空"}
            except EOFError:
                return {"error": "无法获取登录密码，请通过命令行参数提供密码"}

        # 执行登录
        self.login_handler = LoginHandler(headless=self.headless)

        if not self.login_handler.login(username, password):
            return {"error": "登录失败"}

        # 导航到错误链接
        if not self.login_handler.navigate_to_url(error_url):
            return {"error": "无法访问错误链接"}

        # 初始化监测点解析器（使用修复版）
        base_url = "https://monitoring.cloudwise.com"
        self.monitor_parser = MonitorPointParserFinalFixed(self.login_handler.driver, base_url)

        # 获取不可用的监测点（包含自动翻页和备用方案）
        unavailable_points = self.monitor_parser.get_unavailable_monitor_points()

        if not unavailable_points:
            return {
                'timestamp': datetime.now().isoformat(),
                'error_url': error_url,
                'unavailable_points': [],
                'summary': '未找到不可用的监测点'
            }

        # 为每个监测点分类IP
        detailed_points = []
        for point in unavailable_points:
            # 分类IP - 使用响应服务器IP进行分类
            response_server_ip = point.get('响应服务器IP', '')

            # 检测错误类型
            error_type = self._detect_error_type_from_point(point)

            # 先添加到列表，稍后进行IP分类
            point['ip_classification'] = {
                'ip': response_server_ip,
                'is_cdn': False,
                'cdn_provider': None,
                'category': '未知',
                'suggestion': '等待IP归属查询',
                'error_type': error_type
            }

            detailed_points.append(point)

        # 为监测点添加IP归属信息
        detailed_points = self.ip_attribution.enhance_monitor_points_with_attribution(detailed_points)

        # 根据IP归属信息进行IP分类
        for point in detailed_points:
            response_server_ip = point.get('响应服务器IP', '')
            ip_attribution = point.get('ip_attribution', {})
            attribution = ip_attribution.get('attribution', '')
            error_type = point.get('ip_classification', {}).get('error_type', '')

            if response_server_ip:
                ip_classification = self.ip_classifier.classify_ip(response_server_ip, attribution, error_type)
                point['ip_classification'] = ip_classification

        # 截图保存（不可用监测点页面）- 已注释掉
        # screenshot_filename = f"unavailable_monitors_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
        # self.monitor_parser.take_unavailable_screenshot(screenshot_filename)
        screenshot_filename = None

        # 生成统计信息
        summary = self._generate_monitor_summary(detailed_points)

        analysis_report = {
            'timestamp': datetime.now().isoformat(),
            'error_url': error_url,
            'unavailable_points': detailed_points,
            'screenshot': screenshot_filename,
            'summary': summary
        }

        return analysis_report

    def _is_slow_response_point(self, point: dict) -> bool:
        """检查监测点是否为响应时间过长（>5000ms）"""
        response_time = point.get('响应时长', '')
        if response_time:
            try:
                response_time_float = float(response_time)
                return response_time_float > 5000
            except ValueError:
                pass
        return False

    def _detect_error_type_from_point(self, point: dict) -> str:
        """从监测点信息中检测错误类型"""
        result = point.get('result', '')
        status = point.get('status', '')
        response_time = point.get('响应时长', '')

        # 检测响应时间过长
        if self._is_slow_response_point(point):
            return 'response_timeout'

        # 检测Ping监控不可用（数据包全部丢弃）
        if '数据包全部丢弃' in str(point):
            return 'ping_unavailable'

        # 检测响应时间过长
        if response_time:
            try:
                response_time_float = float(response_time)
                if response_time_float > 5000:
                    return 'response_timeout'
            except ValueError:
                pass

        # 检测常规不可用
        if result in ['不可用', '异常', '失败', '宕机'] or status in ['不可用', '异常', '失败', '宕机']:
            return 'unavailable'

        return 'unknown'

    def _generate_monitor_summary(self, monitor_points: list) -> str:
        """生成监测点统计摘要"""
        if not monitor_points:
            return "未找到不可用的监测点"

        total_count = len(monitor_points)
        cdn_count = sum(1 for p in monitor_points if p.get('ip_classification', {}).get('is_cdn', False))
        non_cdn_count = total_count - cdn_count

        # 统计响应时间超过5000ms的监测点
        slow_response_count = sum(1 for p in monitor_points if self._is_slow_response_point(p))
        fast_response_count = total_count - slow_response_count

        summary_lines = [
            f"不可用监测点总数: {total_count}",
            f"CDN IP监测点: {cdn_count}",
            f"非CDN IP监测点: {non_cdn_count}",
            f"响应时间>5000ms的监测点: {slow_response_count}",
            f"响应时间≤5000ms的监测点: {fast_response_count}",
            "",
            "详细列表:"
        ]

        for i, point in enumerate(monitor_points, 1):
            ip_class = point.get('ip_classification', {})
            ip_type = f"CDN ({ip_class.get('cdn_provider', '未知')})" if ip_class.get('is_cdn') else "非CDN"
            suggestion = ip_class.get('suggestion', '未知')
            error_type = ip_class.get('error_type', '未知')

            # 获取IP归属信息
            ip_attribution = point.get('ip_attribution', {})
            attribution = ip_attribution.get('attribution', '未知')
            city = ip_attribution.get('city', '未知')
            isp = ip_attribution.get('isp', '未知')

            # 错误类型映射
            error_type_map = {
                'ping_unavailable': 'Ping监控不可用（数据包全部丢弃）',
                'response_timeout': '响应时间过长',
                'unavailable': '服务不可用',
                'unknown': '未知错误'
            }

            summary_lines.append(f"\n{i}. 监测点名称: {point.get('name', '未知')}")
            summary_lines.append(f"   结果: {point.get('result', '未知')}")
            summary_lines.append(f"   状态: {point.get('status', '未知')}")
            summary_lines.append(f"   错误类型: {error_type_map.get(error_type, error_type)}")
            summary_lines.append(f"   客户端IP: {point.get('客户端IP', '未获取')}")
            summary_lines.append(f"   响应服务器IP: {point.get('响应服务器IP', '未获取')}")
            summary_lines.append(f"   IP归属: {attribution}")
            summary_lines.append(f"   城市: {city}")
            summary_lines.append(f"   运营商: {isp}")
            summary_lines.append(f"   IP类型: {ip_type}")
            summary_lines.append(f"   处理建议: {suggestion}")

        return '\n'.join(summary_lines)

    def print_monitor_report(self, analysis_result: dict):
        """打印监测点分析报告"""
        summary = analysis_result['summary']
        print(summary)

    def save_monitor_report(self, analysis_result: dict, filename: str = None):
        """保存监测点分析报告为Markdown格式"""
        if not filename:
            filename = f"monitor_points_analysis_{datetime.now().strftime('%Y%m%d_%H%M%S')}.md"

        try:
            with open(filename, 'w', encoding='utf-8') as f:
                # 写入Markdown格式的报告
                f.write("# 监测点分析报告\n\n")
                f.write(f"**分析时间:** {analysis_result['timestamp']}\n\n")
                f.write(f"**错误链接:** {analysis_result['error_url']}\n\n")

                # 写入摘要信息
                summary = analysis_result['summary']
                f.write("## 摘要\n\n")
                f.write(summary)
                f.write("\n\n")

                # 写入详细列表
                f.write("## 详细列表\n\n")
                for i, point in enumerate(analysis_result['unavailable_points'], 1):
                    ip_class = point.get('ip_classification', {})
                    ip_type = f"CDN ({ip_class.get('cdn_provider', '未知')})" if ip_class.get('is_cdn') else "非CDN"
                    suggestion = ip_class.get('suggestion', '未知')
                    error_type = ip_class.get('error_type', '未知')

                    # 获取IP归属信息
                    ip_attribution = point.get('ip_attribution', {})
                    attribution = ip_attribution.get('attribution', '未知')
                    city = ip_attribution.get('city', '未知')
                    isp = ip_attribution.get('isp', '未知')

                    # 错误类型映射
                    error_type_map = {
                        'ping_unavailable': 'Ping监控不可用（数据包全部丢弃）',
                        'response_timeout': '响应时间过长',
                        'unavailable': '服务不可用',
                        'unknown': '未知错误'
                    }

                    f.write(f"### {i}. {point.get('name', '未知')}\n\n")
                    f.write(f"- **结果:** {point.get('result', '未知')}\n")
                    f.write(f"- **状态:** {point.get('status', '未知')}\n")
                    f.write(f"- **错误类型:** {error_type_map.get(error_type, error_type)}\n")
                    f.write(f"- **客户端IP:** {point.get('客户端IP', '未获取')}\n")
                    f.write(f"- **响应服务器IP:** {point.get('响应服务器IP', '未获取')}\n")
                    f.write(f"- **IP归属:** {attribution}\n")
                    f.write(f"- **城市:** {city}\n")
                    f.write(f"- **运营商:** {isp}\n")
                    f.write(f"- **IP类型:** {ip_type}\n")
                    f.write(f"- **处理建议:** {suggestion}\n\n")

            print(f"分析报告已保存到: {filename}")
        except Exception as e:
            print(f"保存报告失败: {e}")

    def close(self):
        """关闭浏览器"""
        if self.login_handler:
            self.login_handler.close()


def main():
    """主函数"""
    if len(sys.argv) < 2:
        print("用法: python monitor_analyzer_final.py <错误链接> [用户名] [密码] [cookie]")
        print("示例1: python monitor_analyzer_final.py https://monitoring.cloudwise.com/#/monitor/detail/123 user@example.com password your_cookie_string")
        print("示例2: python monitor_analyzer_final.py https://monitoring.cloudwise.com/#/monitor/detail/123 user@example.com password cookie=your_cookie_string")
        print()
        print("参数说明:")
        print("  <错误链接>: 必需，监控宝错误链接")
        print("  [用户名]: 可选，登录邮箱")
        print("  [密码]: 可选，登录密码")
        print("  [cookie]: 可选，IP归属查询的认证Cookie（直接输入字符串或cookie=xxx格式）")
        print()
        print("功能说明:")
        print("  1. 自动登录监控宝平台")
        print("  2. 打开给定的错误链接")
        print("  3. 筛选页面中'不可用'的监测点")
        print("  4. 自动翻页查找所有不可用监测点")
        print("  5. 点击每个监测点的右箭头链接获取详细IP信息")
        print("  6. 统计并列出所有不可用监测点")
        print("  7. 对不可用监测点页面进行截图")
        print()
        print("最终版改进:")
        print("  1. 严格按照关键词匹配判断标题行")
        print("  2. 忽略'序号 监测点名称 所属地区'等表格")
        print("  3. 只获取'1 天津市移动 不可用...'格式的监测点")
        print("  4. 保留点击最右侧链接获取监测点IP的功能")
        return

    error_url = sys.argv[1]
    username = sys.argv[2] if len(sys.argv) > 2 else None
    password = sys.argv[3] if len(sys.argv) > 3 else None

    # 解析cookie参数
    cookie = None

    # 检查是否有cookie参数
    for i in range(4, len(sys.argv)):
        arg = sys.argv[i]
        if arg.startswith("cookie="):
            cookie = arg[7:]
            print(f"使用命令行提供的cookie: {cookie[:50]}...")
            break

    # 如果没有明确指定，则将最后一个参数作为cookie
    if not cookie:
        if len(sys.argv) > 4:
            arg = sys.argv[4]
            cookie = arg
            print(f"自动识别为cookie: {cookie[:50]}...")

    if not cookie:
        print("未提供cookie参数，将尝试自动获取认证凭证")

    analyzer = MonitorAnalyzerFinal(headless=True, cookie=cookie)

    try:
        # 分析错误链接（包含不可用监测点筛选）
        analysis_report = analyzer.analyze_error_url(error_url, username, password)

        if "error" in analysis_report:
            print(f"错误: {analysis_report['error']}")
            return

        # 打印报告
        analyzer.print_monitor_report(analysis_report)

        # 保存报告（默认保存）
        analyzer.save_monitor_report(analysis_report)

    finally:
        analyzer.close()


if __name__ == "__main__":
    main()