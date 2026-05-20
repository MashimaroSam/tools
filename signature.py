import hmac
import hashlib
from datetime import datetime, timezone
from urllib.parse import quote, urlparse, parse_qs


def generate_signature(
    ak,
    sk,
    method,
    uri,
    host,
    query_params=None,
    body="",
    content_type="application/json",
):
    """
    生成融合云认证签名

    参数:
        ak: Access Key
        sk: Secret Key
        method: HTTP方法 (GET/POST等)
        uri: 请求URI (如 /domain/ssl/cert/example.com)
        host: 主机名 (如 production-osdp.api.xiaomi.net)
        query_params: 查询参数字典 (可选)
        body: 请求体 (可选, GET请求为空字符串)
        content_type: Content-Type (可选, 默认 application/json)

    返回:
        dict: 包含Authorization和其他必要header
    """

    # 1. 生成时间戳
    x_sdk_date = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    # 2. 构造规范URI (必须以/结尾)
    canonical_uri = uri if uri.endswith("/") else uri + "/"

    # 3. 构造规范查询字符串
    if query_params:
        # 对参数名和值进行URI编码并排序
        encoded_params = []
        for key in sorted(query_params.keys()):
            encoded_key = quote(str(key), safe="-_.~")
            # 处理数组参数
            if isinstance(query_params[key], list):
                for val in query_params[key]:
                    encoded_val = quote(str(val), safe="-_.~")
                    encoded_params.append(f"{encoded_key}={encoded_val}")
            else:
                encoded_val = quote(str(query_params[key]), safe="-_.~")
                encoded_params.append(f"{encoded_key}={encoded_val}")
        canonical_query_string = "&".join(encoded_params)
    else:
        canonical_query_string = ""

    # 4. 构造规范消息头
    headers = {"content-type": content_type, "host": host, "x-sdk-date": x_sdk_date}

    # 按键排序并构造规范消息头字符串
    canonical_headers = ""
    for key in sorted(headers.keys()):
        canonical_headers += f"{key}:{headers[key]}\n"

    # 5. 已签名的消息头
    signed_headers = ";".join(sorted(headers.keys()))

    # 6. 计算请求体的SHA256哈希
    payload_hash = hashlib.sha256(body.encode("utf-8") if body else b"").hexdigest()

    # 7. 构造规范请求
    canonical_request = f"{method}\n{canonical_uri}\n{canonical_query_string}\n{canonical_headers}\n{signed_headers}\n{payload_hash}"

    # 8. 对规范请求进行哈希
    hashed_canonical_request = hashlib.sha256(
        canonical_request.encode("utf-8")
    ).hexdigest()

    # 9. 创建待签字符串
    algorithm = "SDK-HMAC-SHA256"
    string_to_sign = f"{algorithm}\n{x_sdk_date}\n{hashed_canonical_request}"

    # 10. 计算签名
    signature = hmac.new(
        sk.encode("utf-8"), string_to_sign.encode("utf-8"), hashlib.sha256
    ).hexdigest()

    # 11. 构造Authorization头
    authorization = f"cloud-auth/1.0 {algorithm} Access={ak}, SignedHeaders={signed_headers}, Signature={signature}"

    # 返回所有必要的header
    return {
        "Authorization": authorization,
        "Content-Type": content_type,
        "Host": host,
        "X-Sdk-Date": x_sdk_date,
    }


# 使用示例
if __name__ == "__main__":
    # 参数配置
    ak = "CAKD0WVWDE5MJZI5YOY"
    sk = "HspmuRVogtCPwlOADsxfXdlRcYqrSOmdaoJggSjY"
    method = "GET"
    domain = "example.com"  # 从前端输入获取
    uri = f"/domain/ssl/cert/{domain}"
    host = "production-osdp.api.xiaomi.net"

    # 生成签名头
    headers = generate_signature(ak, sk, method, uri, host)

    # 打印结果
    print("请求头:")
    for key, value in headers.items():
        print(f"{key}: {value}")

    # 构造完整请求URL
    url = f"http://{host}{uri}"
    print(f"\n完整请求URL: {url}")
