#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
日志分析工具
分析.gz格式的压缩日志文件
"""

import sys
import gzip
import re
from collections import defaultdict
import json


def analyze_log_file(file_path):
    """分析日志文件"""
    try:
        with gzip.open(file_path, "rt", encoding="utf-8", errors="ignore") as f:
            lines = f.readlines()
    except Exception as e:
        return {"error": f"无法读取文件: {str(e)}"}

    total_lines = len(lines)
    if total_lines == 0:
        return {"error": "日志文件为空"}

    # 统计变量
    status_codes = defaultdict(int)
    abnormal_codes = defaultdict(int)
    error_keywords = 0
    cdn_miss = 0
    cdn_hit = 0

    # 时间段分析
    time_periods = defaultdict(
        lambda: {
            "total": 0,
            "code200": 0,
            "code206": 0,
            "code304": 0,
            "code499": 0,
            "abnormal": 0,
        }
    )

    for line in lines:
        parts = line.strip().split("\t")
        if len(parts) < 11:
            continue

        # 统计状态码
        status_code = parts[9]
        status_codes[status_code] += 1

        # 统计异常状态码（403是访问被拒绝，属于异常）
        if status_code not in ["200", "206", "304", "499", ""]:
            abnormal_codes[status_code] += 1

        # 统计CDN命中率
        if len(parts) > 8:
            cache_status = parts[8]
            if cache_status == "MISS":
                cdn_miss += 1
            elif cache_status == "HIT":
                cdn_hit += 1

        # 检查错误关键词
        if re.search(r"error|exception|fail", line, re.IGNORECASE):
            error_keywords += 1

        # 时间段分析（从文件名或时间戳提取）
        if len(parts) > 1:
            timestamp = parts[1]
            if " " in timestamp:
                date_part = timestamp.split(" ")[0]  # 获取日期
                time_part = timestamp.split(" ")[1][:2]  # 获取小时
                period_key = f"{date_part} {time_part}:00~{time_part}:59"

                time_periods[period_key]["total"] += 1
                if status_code == "200":
                    time_periods[period_key]["code200"] += 1
                elif status_code == "206":
                    time_periods[period_key]["code206"] += 1
                elif status_code == "304":
                    time_periods[period_key]["code304"] += 1
                elif status_code == "499":
                    time_periods[period_key]["code499"] += 1
                elif status_code != "":
                    time_periods[period_key]["abnormal"] += 1

    # 计算汇总数据
    normal_requests = (
        status_codes.get("200", 0)
        + status_codes.get("206", 0)
        + status_codes.get("304", 0)
        + status_codes.get("499", 0)
    )
    abnormal_count = sum(abnormal_codes.values())

    # 计算CDN MISS率
    total_cdn = cdn_miss + cdn_hit
    miss_rate = round((cdn_miss / total_cdn * 100), 2) if total_cdn > 0 else 0

    # 判断主要异常
    main_abnormal = "无"
    if abnormal_codes:
        main_abnormal = max(abnormal_codes.items(), key=lambda x: x[1])[0]
        if main_abnormal == "403":
            main_abnormal = "HTTP 403 (拒绝访问)"

    # 判断严重时段
    severe_period = "无"
    max_abnormal = 0
    for period, data in time_periods.items():
        if data["abnormal"] > max_abnormal and data["abnormal"] > 100:
            max_abnormal = data["abnormal"]
            severe_period = period

    # 判断总体评估（排除少量403的情况）
    code_403_count = status_codes.get("403", 0)

    # 如果403数量很少（少于总行数的1%），视为正常防护
    # 如果403数量很多（超过总行数的10%），视为异常
    if code_403_count > total_lines * 0.1:
        overall_assessment = "异常"
    elif code_403_count > 0 and code_403_count < total_lines * 0.01:
        # 403数量很少，检查其他异常
        real_abnormal_count = abnormal_count - code_403_count
        if real_abnormal_count > total_lines * 0.5:
            overall_assessment = "异常"
        elif real_abnormal_count > total_lines * 0.1:
            overall_assessment = "警告"
        else:
            overall_assessment = "正常"
    else:
        # 没有403或403数量在1%-10%之间，检查所有异常
        if abnormal_count > total_lines * 0.5:
            overall_assessment = "异常"
        elif abnormal_count > total_lines * 0.1:
            overall_assessment = "警告"
        else:
            overall_assessment = "正常"

    # 构建时间段分析数组
    time_period_analysis = []
    for period, data in sorted(time_periods.items()):
        # 判断该时间段是否有异常（排除少量403的情况）
        period_abnormal = data["abnormal"]
        period_total = data["total"]

        # 如果异常数量很少（少于总行数的1%），视为正常防护
        if period_abnormal > 0 and period_abnormal < period_total * 0.01:
            has_abnormal = False
        else:
            has_abnormal = period_abnormal > 0

        time_period_analysis.append(
            {
                "timeRange": period,
                "totalLines": data["total"],
                "code200": data["code200"],
                "code206": data["code206"],
                "code304": data["code304"],
                "code499": data["code499"],
                "abnormalCount": data["abnormal"],
                "hasAbnormal": has_abnormal,
            }
        )

    result = {
        "totalLines": total_lines,
        "normalRequests": normal_requests,
        "abnormalStatusCodes": abnormal_count,
        "errorKeywords": error_keywords,
        "httpStatusCodes": dict(status_codes),
        "timeRange": "00:00~23:59",
        "fileCount": 1,
        "missRate": miss_rate,
        "mainAbnormal": main_abnormal,
        "severePeriod": severe_period,
        "overallAssessment": overall_assessment,
        "timePeriodAnalysis": time_period_analysis,
    }

    # 添加异常分析总结
    result["analysisSummary"] = {
        "mainAbnormalType": main_abnormal,
        "severePeriod": severe_period,
        "overallAssessment": overall_assessment,
        "abnormalCount": abnormal_count,
        "code403Count": code_403_count,
        "explanation": "403状态码表示访问被拒绝，少量403属于正常安全防护，大量403可能表示扫描攻击",
    }

    return result


def analyze_multiple_files(file_paths):
    """分析多个日志文件"""
    total_result = {
        "totalLines": 0,
        "normalRequests": 0,
        "abnormalStatusCodes": 0,
        "errorKeywords": 0,
        "httpStatusCodes": {},
        "timeRange": "00:00~23:59",
        "fileCount": len(file_paths),
        "missRate": 0,
        "mainAbnormal": "无",
        "severePeriod": "无",
        "overallAssessment": "正常",
        "timePeriodAnalysis": [],
    }

    all_time_periods = {}

    for file_path in file_paths:
        result = analyze_log_file(file_path)
        if "error" in result:
            return result

        # 累加统计数据
        total_result["totalLines"] += result["totalLines"]
        total_result["normalRequests"] += result["normalRequests"]
        total_result["abnormalStatusCodes"] += result["abnormalStatusCodes"]
        total_result["errorKeywords"] += result["errorKeywords"]

        # 合并HTTP状态码
        for code, count in result["httpStatusCodes"].items():
            if code in total_result["httpStatusCodes"]:
                total_result["httpStatusCodes"][code] += count
            else:
                total_result["httpStatusCodes"][code] = count

        # 合并时间段分析
        for period in result["timePeriodAnalysis"]:
            period_key = period["timeRange"]
            if period_key not in all_time_periods:
                all_time_periods[period_key] = {
                    "total": 0,
                    "code200": 0,
                    "code206": 0,
                    "code304": 0,
                    "code499": 0,
                    "abnormal": 0,
                }

            all_time_periods[period_key]["total"] += period["totalLines"]
            all_time_periods[period_key]["code200"] += period["code200"]
            all_time_periods[period_key]["code206"] += period["code206"]
            all_time_periods[period_key]["code304"] += period["code304"]
            all_time_periods[period_key]["code499"] += period["code499"]
            all_time_periods[period_key]["abnormal"] += period["abnormalCount"]

    # 计算汇总数据
    total_cdn = total_result["httpStatusCodes"].get("MISS", 0) + total_result[
        "httpStatusCodes"
    ].get("HIT", 0)
    if total_cdn > 0:
        total_result["missRate"] = round(
            (total_result["httpStatusCodes"].get("MISS", 0) / total_cdn * 100), 2
        )

    # 判断主要异常
    abnormal_codes = {
        k: v
        for k, v in total_result["httpStatusCodes"].items()
        if k not in ["200", "206", "304", "499", "MISS", "HIT"]
    }
    if abnormal_codes:
        main_abnormal = max(abnormal_codes.items(), key=lambda x: x[1])[0]
        if main_abnormal == "403":
            total_result["mainAbnormal"] = "HTTP 403 (拒绝访问)"

    # 判断严重时段
    max_abnormal = 0
    for period, data in all_time_periods.items():
        if data["abnormal"] > max_abnormal and data["abnormal"] > 100:
            max_abnormal = data["abnormal"]
            total_result["severePeriod"] = period

    # 判断总体评估（排除少量403的情况）
    abnormal_count = total_result["abnormalStatusCodes"]
    code_403_count = total_result["httpStatusCodes"].get("403", 0)
    total_lines = total_result["totalLines"]

    # 如果403数量很少（少于总行数的1%），视为正常防护
    # 如果403数量很多（超过总行数的10%），视为异常
    if code_403_count > total_lines * 0.1:
        total_result["overallAssessment"] = "异常"
    elif code_403_count > 0 and code_403_count < total_lines * 0.01:
        # 403数量很少，检查其他异常
        real_abnormal_count = abnormal_count - code_403_count
        if real_abnormal_count > total_lines * 0.5:
            total_result["overallAssessment"] = "异常"
        elif real_abnormal_count > total_lines * 0.1:
            total_result["overallAssessment"] = "警告"
        else:
            total_result["overallAssessment"] = "正常"
    else:
        # 没有403或403数量在1%-10%之间，检查所有异常
        if abnormal_count > total_lines * 0.5:
            total_result["overallAssessment"] = "异常"
        elif abnormal_count > total_lines * 0.1:
            total_result["overallAssessment"] = "警告"
        else:
            total_result["overallAssessment"] = "正常"

    # 构建时间段分析数组
    for period, data in sorted(all_time_periods.items()):
        # 判断该时间段是否有异常（排除少量403的情况）
        period_abnormal = data["abnormal"]
        period_total = data["total"]

        # 如果403数量很少（少于总行数的1%），视为正常防护
        if period_abnormal > 0 and period_abnormal < period_total * 0.01:
            has_abnormal = False
        else:
            has_abnormal = period_abnormal > 0

        total_result["timePeriodAnalysis"].append(
            {
                "timeRange": period,
                "totalLines": data["total"],
                "code200": data["code200"],
                "code206": data["code206"],
                "code304": data["code304"],
                "code499": data["code499"],
                "abnormalCount": data["abnormal"],
                "hasAbnormal": has_abnormal,
            }
        )

    # 添加异常分析总结
    total_result["analysisSummary"] = {
        "mainAbnormalType": total_result["mainAbnormal"],
        "severePeriod": total_result["severePeriod"],
        "overallAssessment": total_result["overallAssessment"],
        "abnormalCount": abnormal_count,
        "code403Count": code_403_count,
        "explanation": "403状态码表示访问被拒绝，少量403属于正常安全防护，大量403可能表示扫描攻击",
    }

    return total_result


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(json.dumps({"error": "请提供日志文件路径"}, ensure_ascii=False))
        sys.exit(1)

    file_paths = sys.argv[1:]

    if len(file_paths) == 1:
        result = analyze_log_file(file_paths[0])
    else:
        result = analyze_multiple_files(file_paths)

    print(json.dumps(result, ensure_ascii=False, indent=2))
