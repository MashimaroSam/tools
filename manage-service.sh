#!/bin/bash

# 证书查询工具服务管理脚本

SERVICE_NAME="cert-query-tool.service"

case "$1" in
    start)
        echo "启动 $SERVICE_NAME..."
        systemctl start $SERVICE_NAME
        ;;
    stop)
        echo "停止 $SERVICE_NAME..."
        systemctl stop $SERVICE_NAME
        ;;
    restart)
        echo "重启 $SERVICE_NAME..."
        systemctl restart $SERVICE_NAME
        ;;
    status)
        echo "服务状态:"
        systemctl status $SERVICE_NAME
        ;;
    logs)
        echo "查看日志 (最近20行):"
        journalctl -u $SERVICE_NAME -n 20
        ;;
    enable)
        echo "启用开机自启动..."
        systemctl enable $SERVICE_NAME
        ;;
    disable)
        echo "禁用开机自启动..."
        systemctl disable $SERVICE_NAME
        ;;
    *)
        echo "用法: $0 {start|stop|restart|status|logs|enable|disable}"
        echo ""
        echo "示例:"
        echo "  $0 start    # 启动服务"
        echo "  $0 status   # 查看状态"
        echo "  $0 logs     # 查看日志"
        echo "  $0 enable   # 启用开机自启动"
        exit 1
        ;;
esac