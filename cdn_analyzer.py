#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CDN日志分析工具
专门分析CDN日志中的403错误，区分业务URL和检测URL
"""

import sys
import gzip
import re
from collections import defaultdict
import json
from datetime import datetime


def is_business_url(url):
    """判断是否为业务URL"""
    business_patterns = [
        r"/api/",
        r"/user/",
        r"/order/",
        r"/product/",
        r"/cart/",
        r"/payment/",
        r"/checkout/",
        r"/account/",
        r"/profile/",
        r"/settings/",
        r"/dashboard/",
        r"/search/",
        r"/browse/",
        r"/view/",
        r"/detail/",
    ]

    for pattern in business_patterns:
        if re.search(pattern, url, re.IGNORECASE):
            return True
    return False


def is_detection_url(url):
    """判断是否为检测URL"""
    detection_patterns = [
        r"/health",
        r"/probe",
        r"/check",
        r"/monitor",
        r"/status",
        r"/ping",
        r"/heartbeat",
        r"/ready",
        r"/live",
        r"/metrics",
        r"/actuator",
        r"/swagger",
        r"/favicon",
        r"/robots",
    ]

    for pattern in detection_patterns:
        if re.search(pattern, url, re.IGNORECASE):
            return True
    return False


def analyze_cdn_log(file_path, start_time=None, end_time=None):
    """分析CDN日志文件"""
    try:
        with gzip.open(file_path, "rt", encoding="utf-8", errors="ignore") as f:
            lines = f.readlines()
    except Exception as e:
        return {"error": f"无法读取文件: {str(e)}"}

    total_lines = len(lines)
    if total_lines == 0:
        return {"error": "日志文件为空"}

    # 统计变量
    status_403_urls = defaultdict(int)
    business_403_urls = defaultdict(int)
    detection_403_urls = defaultdict(int)
    other_403_urls = defaultdict(int)

    ip_403_count = defaultdict(int)
    time_403_count = defaultdict(int)

    total_403 = 0
    business_403 = 0
    detection_403 = 0
    other_403 = 0

    for line in lines:
        parts = line.strip().split("\t")
        if len(parts) < 11:
            continue

        # 提取信息
        status_code = parts[9]
        if status_code != "403":
            continue

        total_403 += 1

        # 提取URL（假设第7列是URL）
        url = parts[6] if len(parts) > 6 else "unknown"

        # 提取IP（假设第0列是IP）
        ip = parts[0] if len(parts) > 0 else "unknown"

        # 提取时间戳（假设第1列是时间）
        timestamp = parts[1] if len(parts) > 1 else ""

        # 统计URL
        status_403_urls[url] += 1

        # 分类URL
        if is_business_url(url):
            business_403 += 1
            business_403_urls[url] += 1
        elif is_detection_url(url):
            detection_403 += 1
            detection_403_urls[url] += 1
        else:
            other_403 += 1
            other_403_urls[url] += 1

        # 统计IP
        ip_403_count[ip] += 1

        # 统计时间（按小时）
        if timestamp:
            try:
                # 尝试解析时间戳
                if " " in timestamp:
                    date_part = timestamp.split(" ")[0]
                    time_part = timestamp.split(" ")[1][:2]
                    time_key = f"{date_part} {time_part}:00~{time_part}:59"
                    time_403_count[time_key] += 1
            except:
                pass

    # 获取Top 10 URL
    top_403_urls = sorted(status_403_urls.items(), key=lambda x: x[1], reverse=True)[
        :10
    ]
    top_business_urls = sorted(
        business_403_urls.items(), key=lambda x: x[1], reverse=True
    )[:10]
    top_detection_urls = sorted(
        detection_403_urls.items(), key=lambda x: x[1], reverse=True
    )[:10]
    top_other_urls = sorted(other_403_urls.items(), key=lambda x: x[1], reverse=True)[
        :10
    ]

    # 获取Top 10 IP
    top_ips = sorted(ip_403_count.items(), key=lambda x: x[1], reverse=True)[:10]

    # 计算比例
    business_ratio = round(business_403 / total_403 * 100, 2) if total_403 > 0 else 0
    detection_ratio = round(detection_403 / total_403 * 100, 2) if total_403 > 0 else 0
    other_ratio = round(other_403 / total_403 * 100, 2) if total_403 > 0 else 0

    # 构建时间段分析
    time_analysis = []
    for time_key, count in sorted(time_403_count.items()):
        time_analysis.append({"timeRange": time_key, "403Count": count})

    result = {
        "totalLines": total_lines,
        "total403": total_403,
        "business403": business_403,
        "detection403": detection_403,
        "other403": other_403,
        "businessRatio": business_ratio,
        "detectionRatio": detection_ratio,
        "otherRatio": other_ratio,
        "top403Urls": [{"url": url, "count": count} for url, count in top_403_urls],
        "topBusinessUrls": [
            {"url": url, "count": count} for url, count in top_business_urls
        ],
        "topDetectionUrls": [
            {"url": url, "count": count} for url, count in top_detection_urls
        ],
        "topOtherUrls": [{"url": url, "count": count} for url, count in top_other_urls],
        "topIps": [{"ip": ip, "count": count} for ip, count in top_ips],
        "timeAnalysis": time_analysis,
        "fileAnalyzed": file_path,
    }

    # 添加分析总结
    result["analysisSummary"] = {
        "mainFinding": "",
        "businessImpact": "",
        "detectionImpact": "",
        "recommendation": "",
    }

    # 生成分析总结
    if total_403 == 0:
        result["analysisSummary"]["mainFinding"] = "日志中没有发现403错误"
    else:
        if business_ratio > 50:
            result["analysisSummary"]["mainFinding"] = (
                "403错误主要来自业务URL，可能存在权限配置问题"
            )
            result["analysisSummary"]["businessImpact"] = (
                "高比例的业务URL 403错误可能影响用户体验"
            )
        elif detection_ratio > 50:
            result["analysisSummary"]["mainFinding"] = (
                "403错误主要来自检测URL，属于正常安全防护"
            )
            result["analysisSummary"]["detectionImpact"] = (
                "检测URL的403错误通常是安全扫描或健康检查"
            )
        else:
            result["analysisSummary"]["mainFinding"] = (
                "403错误分布较为均匀，需要进一步分析"
            )

        if len(top_ips) > 0 and top_ips[0][1] > total_403 * 0.1:
            result["analysisSummary"]["recommendation"] = (
                f"IP {top_ips[0][0]} 产生了大量403错误，建议检查是否为恶意扫描"
            )

    return result


def analyze_multiple_files(file_paths, start_time=None, end_time=None):
    """分析多个CDN日志文件"""
    total_result = {
        "totalLines": 0,
        "total403": 0,
        "business403": 0,
        "detection403": 0,
        "other403": 0,
        "businessRatio": 0,
        "detectionRatio": 0,
        "otherRatio": 0,
        "top403Urls": [],
        "topBusinessUrls": [],
        "topDetectionUrls": [],
        "topOtherUrls": [],
        "topIps": [],
        "timeAnalysis": [],
        "fileAnalyzed": file_paths,
    }

    all_status_403_urls = defaultdict(int)
    all_business_403_urls = defaultdict(int)
    all_detection_403_urls = defaultdict(int)
    all_other_403_urls = defaultdict(int)
    all_ip_403_count = defaultdict(int)
    all_time_403_count = defaultdict(int)

    for file_path in file_paths:
        result = analyze_cdn_log(file_path, start_time, end_time)
        if "error" in result:
            return result

        # 累加统计数据
        total_result["totalLines"] += result["totalLines"]
        total_result["total403"] += result["total403"]
        total_result["business403"] += result["business403"]
        total_result["detection403"] += result["detection403"]
        total_result["other403"] += result["other403"]

        # 合并URL统计
        for item in result["top403Urls"]:
            url = item["url"]
            count = item["count"]
            if url in all_status_403_urls:
                all_status_403_urls[url] += count
            else:
                all_status_403_urls[url] = count

        for item in result["topBusinessUrls"]:
            url = item["url"]
            count = item["count"]
            if url in all_business_403_urls:
                all_business_403_urls[url] += count
            else:
                all_business_403_urls[url] = count

        for item in result["topDetectionUrls"]:
            url = item["url"]
            count = item["count"]
            if url in all_detection_403_urls:
                all_detection_403_urls[url] += count
            else:
                all_detection_403_urls[url] = count

        for item in result["topOtherUrls"]:
            url = item["url"]
            count = item["count"]
            if url in all_other_403_urls:
                all_other_403_urls[url] += count
            else:
                all_other_403_urls[url] = count

        # 合并IP统计
        for item in result["topIps"]:
            ip = item["ip"]
            count = item["count"]
            if ip in all_ip_403_count:
                all_ip_403_count[ip] += count
            else:
                all_ip_403_count[ip] = count

        # 合并时间统计
        for item in result["timeAnalysis"]:
            time_key = item["timeRange"]
            count = item["403Count"]
            if time_key in all_time_403_count:
                all_time_403_count[time_key] += count
            else:
                all_time_403_count[time_key] = count

    # 计算比例
    if total_result["total403"] > 0:
        total_result["businessRatio"] = round(
            total_result["business403"] / total_result["total403"] * 100, 2
        )
        total_result["detectionRatio"] = round(
            total_result["detection403"] / total_result["total403"] * 100, 2
        )
        total_result["otherRatio"] = round(
            total_result["other403"] / total_result["total403"] * 100, 2
        )

    # 获取Top 10
    total_result["top403Urls"] = [
        {"url": url, "count": count}
        for url, count in sorted(
            all_status_403_urls.items(), key=lambda x: x[1], reverse=True
        )[:10]
    ]
    total_result["topBusinessUrls"] = [
        {"url": url, "count": count}
        for url, count in sorted(
            all_business_403_urls.items(), key=lambda x: x[1], reverse=True
        )[:10]
    ]
    total_result["topDetectionUrls"] = [
        {"url": url, "count": count}
        for url, count in sorted(
            all_detection_403_urls.items(), key=lambda x: x[1], reverse=True
        )[:10]
    ]
    total_result["topOtherUrls"] = [
        {"url": url, "count": count}
        for url, count in sorted(
            all_other_403_urls.items(), key=lambda x: x[1], reverse=True
        )[:10]
    ]
    total_result["topIps"] = [
        {"ip": ip, "count": count}
        for ip, count in sorted(
            all_ip_403_count.items(), key=lambda x: x[1], reverse=True
        )[:10]
    ]
    total_result["timeAnalysis"] = [
        {"timeRange": time_key, "403Count": count}
        for time_key, count in sorted(all_time_403_count.items())
    ]

    # 添加分析总结
    total_result["analysisSummary"] = {
        "mainFinding": "",
        "businessImpact": "",
        "detectionImpact": "",
        "recommendation": "",
    }

    # 生成分析总结
    if total_result["total403"] == 0:
        total_result["analysisSummary"]["mainFinding"] = "日志中没有发现403错误"
    else:
        if total_result["businessRatio"] > 50:
            total_result["analysisSummary"]["mainFinding"] = (
                "403错误主要来自业务URL，可能存在权限配置问题"
            )
            total_result["analysisSummary"]["businessImpact"] = (
                "高比例的业务URL 403错误可能影响用户体验"
            )
        elif total_result["detectionRatio"] > 50:
            total_result["analysisSummary"]["mainFinding"] = (
                "403错误主要来自检测URL，属于正常安全防护"
            )
            total_result["analysisSummary"]["detectionImpact"] = (
                "检测URL的403错误通常是安全扫描或健康检查"
            )
        else:
            total_result["analysisSummary"]["mainFinding"] = (
                "403错误分布较为均匀，需要进一步分析"
            )

        if (
            len(total_result["topIps"]) > 0
            and total_result["topIps"][0]["count"] > total_result["total403"] * 0.1
        ):
            total_result["analysisSummary"]["recommendation"] = (
                f"IP {total_result['topIps'][0]['ip']} 产生了大量403错误，建议检查是否为恶意扫描"
            )

    return total_result


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(json.dumps({"error": "请提供CDN日志文件路径"}, ensure_ascii=False))
        sys.exit(1)

    file_paths = sys.argv[1:]

    # 支持时间范围参数（可选）
    start_time = None
    end_time = None
    if len(sys.argv) > 3 and sys.argv[2] == "--time":
        time_range = sys.argv[3]
        if "-" in time_range:
            start_time, end_time = time_range.split("-")

    if len(file_paths) == 1:
        result = analyze_cdn_log(file_paths[0], start_time, end_time)
    else:
        result = analyze_multiple_files(file_paths, start_time, end_time)

    print(json.dumps(result, ensure_ascii=False, indent=2))
