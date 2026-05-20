const crypto = require('crypto');

/**
 * 生成融合云认证签名
 * @param {string} ak - Access Key
 * @param {string} sk - Secret Key
 * @param {string} method - HTTP方法 (GET/POST等)
 * @param {string} uri - 请求URI
 * @param {string} host - 主机名
 * @param {Object} queryParams - 查询参数字典 (可选)
 * @param {string} body - 请求体 (可选, GET请求为空字符串)
 * @param {string} contentType - Content-Type (可选, 默认 application/json)
 * @returns {Object} 包含Authorization和其他必要header
 */
function generateSignature(ak, sk, method, uri, host, queryParams = null, body = '', contentType = 'application/json') {
    // 1. 生成时间戳
    const xSdkDate = new Date().toISOString().replace(/[-:]/g, '').split('.')[0] + 'Z';
    
    // 2. 构造规范URI (必须以/结尾)
    const canonicalUri = uri.endsWith('/') ? uri : uri + '/';
    
    // 3. 构造规范查询字符串
    let canonicalQueryString = '';
    if (queryParams && Object.keys(queryParams).length > 0) {
        const encodedParams = [];
        for (const key of Object.keys(queryParams).sort()) {
            const encodedKey = encodeURIComponent(key);
            const value = queryParams[key];
            
            // 处理数组参数
            if (Array.isArray(value)) {
                value.forEach(val => {
                    const encodedVal = encodeURIComponent(val);
                    encodedParams.push(`${encodedKey}=${encodedVal}`);
                });
            } else {
                const encodedVal = encodeURIComponent(value);
                encodedParams.push(`${encodedKey}=${encodedVal}`);
            }
        }
        canonicalQueryString = encodedParams.join('&');
    }
    
    // 4. 构造规范消息头
    const headers = {
        'content-type': contentType,
        'host': host,
        'x-sdk-date': xSdkDate
    };
    
    // 按键排序并构造规范消息头字符串
    let canonicalHeaders = '';
    const sortedKeys = Object.keys(headers).sort();
    sortedKeys.forEach(key => {
        canonicalHeaders += `${key}:${headers[key]}\n`;
    });
    
    // 5. 已签名的消息头
    const signedHeaders = sortedKeys.join(';');
    
    // 6. 计算请求体的SHA256哈希
    const payloadHash = crypto.createHash('sha256').update(body || '').digest('hex');
    
    // 7. 构造规范请求
    const canonicalRequest = `${method}\n${canonicalUri}\n${canonicalQueryString}\n${canonicalHeaders}\n${signedHeaders}\n${payloadHash}`;
    
    // 8. 对规范请求进行哈希
    const hashedCanonicalRequest = crypto.createHash('sha256').update(canonicalRequest).digest('hex');
    
    // 9. 创建待签字符串
    const algorithm = 'SDK-HMAC-SHA256';
    const stringToSign = `${algorithm}\n${xSdkDate}\n${hashedCanonicalRequest}`;
    
    // 10. 计算签名
    const signature = crypto.createHmac('sha256', sk).update(stringToSign).digest('hex');
    
    // 11. 构造Authorization头
    const authorization = `cloud-auth/1.0 ${algorithm} Access=${ak}, SignedHeaders=${signedHeaders}, Signature=${signature}`;
    
    // 返回所有必要的header（注意大小写：X-Sdk-Date 需要小写用于签名，但发送时用大写）
    return {
        'Authorization': authorization,
        'Content-Type': contentType,
        'Host': host,
        'X-Sdk-Date': xSdkDate,
        'x-sdk-date': xSdkDate  // 同时提供小写版本用于签名验证
    };
}

module.exports = { generateSignature };
