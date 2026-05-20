const express = require('express');
const { exec } = require('child_process');
const path = require('path');
const http = require('http');
const https = require('https');
const fs = require('fs');
const fileUpload = require('express-fileupload');
const { generateSignature } = require('./signature.js');

const app = express();
const PORT = 3000;

// 中间件
app.use(express.json());
app.use(fileUpload({
    limits: { fileSize: 50 * 1024 * 1024 }, // 50MB限制
    useTempFiles: true,
    tempFileDir: '/tmp/'
}));

// 环境识别配置
const ENV_PATTERNS = {
    '测试环境': ['stag', 'staging', 'test', 'testing', 'dev', 'development', 'qa', 'uat', 'sit'],
    '预发环境': ['prev', 'preview', 'pre', 'pre-release'],
    '预生产环境': ['preprd', 'pre-prod', 'preprod', 'preproduction'],
    '生产环境': [] // 默认为生产环境
};

// 识别域名环境
function detectEnvironment(domain) {
    const lowerDomain = domain.toLowerCase();
    
    // 检查每个环境的模式
    for (const [envName, patterns] of Object.entries(ENV_PATTERNS)) {
        if (envName === '生产环境') continue; // 生产环境单独处理
        
        for (const pattern of patterns) {
            // 匹配子域名模式：xxx.pattern.xxx
            const subdomainPattern = new RegExp(`(^|\\.)${pattern}\\.`);
            if (subdomainPattern.test(lowerDomain)) {
                return envName;
            }
            
            // 匹配路径中的模式
            if (lowerDomain.includes(`.${pattern}.`)) {
                return envName;
            }
        }
    }
    
    // 如果没有匹配到特殊环境，则判断为生产环境
    // 但排除明显包含测试关键词的域名
    const testKeywords = ['test', 'testing', 'dev', 'stag', 'staging'];
    for (const keyword of testKeywords) {
        if (lowerDomain.includes(keyword)) {
            return '测试环境';
        }
    }
    
    return '生产环境';
}

// API接口：日志分析（在静态文件服务之前）
app.post('/api/analyze-log', async (req, res) => {
    try {
        // 获取上传的文件
        if (!req.files || !req.files.logFiles) {
            return res.status(400).json({ error: '请上传日志文件' });
        }

        let logFiles = req.files.logFiles;
        
        // 确保是数组格式（单个文件时不是数组）
        if (!Array.isArray(logFiles)) {
            logFiles = [logFiles];
        }

        // 检查文件类型
        for (let file of logFiles) {
            if (!file.name.endsWith('.gz')) {
                return res.status(400).json({ error: `文件 ${file.name} 不是.gz格式` });
            }
        }

        // 创建临时目录
        const tempDir = path.join(__dirname, 'temp');
        if (!fs.existsSync(tempDir)) {
            fs.mkdirSync(tempDir, { recursive: true });
        }

        // 保存所有上传的文件
        const tempPaths = [];
        for (let file of logFiles) {
            const tempPath = path.join(tempDir, `${Date.now()}_${file.name}`);
            await file.mv(tempPath);
            tempPaths.push(tempPath);
        }

        // 分析日志文件
        const analysisResult = await analyzeLogFiles(tempPaths);

        // 删除临时文件
        for (let tempPath of tempPaths) {
            try {
                fs.unlinkSync(tempPath);
            } catch (e) {
                console.warn('删除临时文件失败:', tempPath, e.message);
            }
        }

        res.json(analysisResult);

    } catch (error) {
        console.error('日志分析错误:', error);
        console.error('错误堆栈:', error.stack);
        // 确保返回JSON格式
        if (!res.headersSent) {
            res.status(500).json({ error: `分析失败: ${error.message}` });
        }
    }
});

// API接口：监控告警分析
app.post('/api/monitor-alerts', async (req, res) => {
    const { errorUrl, username, password, cookie } = req.body;
    
    if (!errorUrl) {
        return res.status(400).json({ error: '错误链接不能为空' });
    }
    
    try {
        // 构建Python脚本路径
        const pythonScript = '/mnt/c/Users/沈鸿杰/cloudwisemonitor/demo/monitor_analyzer_final.py';
        const pythonPath = 'python3';
        
        // 构建命令行参数
        const args = [errorUrl];
        if (username) args.push(username);
        if (password) args.push(password);
        if (cookie) args.push(cookie);
        
        const command = `${pythonPath} "${pythonScript}" ${args.map(arg => `"${arg}"`).join(' ')}`;
        
        console.log(`执行监控分析命令: ${command}`);
        
        // 执行Python脚本
        exec(command, { timeout: 300000 }, (error, stdout, stderr) => {
            if (error) {
                console.error(`执行错误: ${error.message}`);
                return res.status(500).json({ error: `执行失败: ${error.message}` });
            }
            
            if (stderr) {
                console.error(`脚本错误: ${stderr}`);
            }
            
            try {
                // 尝试解析JSON输出
                const result = JSON.parse(stdout);
                res.json(result);
            } catch (parseError) {
                // 如果不是JSON，返回原始输出
                console.log(`Python输出: ${stdout}`);
                res.json({ 
                    success: true, 
                    output: stdout,
                    message: '脚本执行完成，但输出不是JSON格式'
                });
            }
        });
    } catch (error) {
        console.error(`API错误: ${error.message}`);
        res.status(500).json({ error: `服务器错误: ${error.message}` });
    }
});

// 日志分析函数（支持多个文件）
async function analyzeLogFiles(filePaths) {
    return new Promise((resolve, reject) => {
        const { exec } = require('child_process');
        
        // 使用Python脚本进行分析
        const pythonScript = path.join(__dirname, 'log_analyzer.py');
        
        // 构建命令行参数（多个文件）
        const filesArg = filePaths.map(f => `"${f}"`).join(' ');
        const command = `python3 "${pythonScript}" ${filesArg}`;

        exec(command, { timeout: 300000 }, (error, stdout, stderr) => {
            if (error) {
                console.error('Python脚本错误:', error);
                console.error('stderr:', stderr);
                console.error('stdout:', stdout);
                reject(error);
                return;
            }

            if (stderr) {
                console.error('Python脚本stderr:', stderr);
            }

            try {
                const result = JSON.parse(stdout);
                if (result.error) {
                    reject(new Error(result.error));
                } else {
                    resolve(result);
                }
            } catch (parseError) {
                console.error('JSON解析错误:', parseError);
                console.error('stdout前500字符:', stdout.substring(0, 500));
                console.error('stdout后500字符:', stdout.substring(stdout.length - 500));
                reject(new Error('解析分析结果失败: ' + parseError.message));
            }
        });
    });
}

// 日志分析工具页面
app.get('/log-analyzer', (req, res) => {
    res.sendFile(path.join(__dirname, 'log-analyzer.html'));
});

// 页面路由（在静态文件服务之前）
app.get('/', (req, res) => {
    res.sendFile(path.join(__dirname, 'index-landing.html'));
});

app.get('/cert-query', (req, res) => {
    res.sendFile(path.join(__dirname, 'index.html'));
});

app.get('/monitor-alerts', (req, res) => {
    res.sendFile(path.join(__dirname, 'monitor-alerts.html'));
});

app.get('/log-analyzer', (req, res) => {
    res.sendFile(path.join(__dirname, 'log-analyzer.html'));
});

// 静态文件服务（在最后）
app.use(express.static(__dirname));

// 启动服务器
app.listen(PORT, () => {
    console.log(`服务器运行在 http://localhost:${PORT}`);
});