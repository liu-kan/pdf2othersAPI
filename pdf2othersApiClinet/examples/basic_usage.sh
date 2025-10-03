#!/bin/bash

# PDF2others API 客户端基础使用示例

# 设置变量
API_KEY="FTLb1T12DALL39kZqCVoY/FiPxvcQHSCPPoooHKoYDQ"  # 替换为您的API密钥
API_URL="http://localhost:8000"
SOURCE_DIR="/path/to/pdf/files"                          # 替换为您的PDF文件目录
OUTPUT_DIR="/path/to/output"                             # 替换为您的输出目录

echo "📚 PDF2others API 客户端基础使用示例"
echo "========================================"

# 示例1: 基础转换（Markdown + 文本）
echo ""
echo "🔄 示例1: 基础转换"
echo "转换单个目录的PDF为Markdown和文本格式..."

../pdf2others-client \
    --api-key "$API_KEY" \
    --api-url "$API_URL" \
    -d "$SOURCE_DIR" \
    -o "$OUTPUT_DIR" \
    -t "md,txt" \
    --structured

echo "✅ 基础转换完成！输出文件保存在: $OUTPUT_DIR"

# 示例2: 只转换为Markdown
echo ""
echo "🔄 示例2: 只转换为Markdown"

../pdf2others-client \
    --api-key "$API_KEY" \
    --api-url "$API_URL" \
    -d "$SOURCE_DIR" \
    -o "${OUTPUT_DIR}_md_only" \
    -t "md" \
    --structured

echo "✅ Markdown转换完成！"

# 示例3: 测试API连接
echo ""
echo "🔄 示例3: 测试API连接"

../pdf2others-client test-connection \
    --api-key "$API_KEY" \
    --api-url "$API_URL"

# 示例4: 扫描PDF文件（不执行转换）
echo ""
echo "🔄 示例4: 扫描PDF文件"
echo "按文件名从新到旧列出最近的10个PDF..."

../pdf2others-client scan \
    "$SOURCE_DIR" \
    --recursive \
    --order new2old \
    --max-files 10

echo ""
echo "🎉 所有示例完成！"
echo "💡 提示:"
echo "   - 请根据实际情况修改脚本中的路径和API密钥"
echo "   - 使用 --help 查看所有可用选项"
echo "   - 使用 --dry-run 进行试运行测试"
