#!/bin/bash

# PDF2others API 客户端高级使用示例

# 设置变量
API_KEY="FTLb1T12DALL39kZqCVoY/FiPxvcQHSCPPoooHKoYDQ"  # 替换为您的API密钥
API_URL="http://localhost:8000"
SOURCE_DIR1="/path/to/pdf/files1"                       # 替换为您的第一个PDF目录
SOURCE_DIR2="/path/to/pdf/files2"                       # 替换为您的第二个PDF目录
OUTPUT_DIR="/path/to/output"                            # 替换为您的输出目录

echo "🚀 PDF2others API 客户端高级使用示例"
echo "=========================================="

# 示例1: 递归扫描多目录，下载所有格式
echo ""
echo "🔄 示例1: 多目录递归处理，下载所有格式"
echo "处理多个目录，递归扫描，下载所有文件类型..."

../pdf2others-client \
    --api-key "$API_KEY" \
    --api-url "$API_URL" \
    -d "$SOURCE_DIR1" \
    -d "$SOURCE_DIR2" \
    --recursive \
    -o "$OUTPUT_DIR" \
    -t "all" \
    --structured \
    --concurrency 5 \
    --resume \
    --verbose

echo "✅ 多目录处理完成！"

# 示例2: 高并发处理（仅转换格式，不含原PDF）
echo ""
echo "🔄 示例2: 高并发处理，只下载转换格式"

../pdf2others-client \
    --api-key "$API_KEY" \
    --api-url "$API_URL" \
    -d "$SOURCE_DIR1" \
    --recursive \
    -o "${OUTPUT_DIR}_converted_only" \
    -t "alltrans" \
    --structured \
    --concurrency 8 \
    --resume

echo "✅ 高并发处理完成！"

# 示例3: 平铺模式输出
echo ""
echo "🔄 示例3: 平铺模式输出"
echo "所有文件输出到同一目录..."

../pdf2others-client \
    --api-key "$API_KEY" \
    --api-url "$API_URL" \
    -d "$SOURCE_DIR1" \
    -o "${OUTPUT_DIR}_flat" \
    -t "md,txt" \
    --flat \
    --concurrency 4

echo "✅ 平铺模式处理完成！"

# 示例4: 强制重新处理所有文件
echo ""
echo "🔄 示例4: 强制重新处理"
echo "忽略之前的处理状态，重新处理所有文件..."

../pdf2others-client \
    --api-key "$API_KEY" \
    --api-url "$API_URL" \
    -d "$SOURCE_DIR1" \
    -o "${OUTPUT_DIR}_forced" \
    -t "md,txt,jpg" \
    --structured \
    --force \
    --verbose

echo "✅ 强制重新处理完成！"

# 示例5: 试运行模式
echo ""
echo "🔄 示例5: 试运行模式"
echo "检查将要处理的文件，不实际执行转换..."

../pdf2others-client \
    --api-key "$API_KEY" \
    --api-url "$API_URL" \
    -d "$SOURCE_DIR1" \
    -d "$SOURCE_DIR2" \
    --recursive \
    -o "${OUTPUT_DIR}_dryrun" \
    -t "all" \
    --structured \
    --dry-run \
    --verbose

echo "✅ 试运行完成！"

# 示例6: 静默模式处理
echo ""
echo "🔄 示例6: 静默模式处理"
echo "静默处理，只显示错误信息..."

../pdf2others-client \
    --api-key "$API_KEY" \
    --api-url "$API_URL" \
    -d "$SOURCE_DIR1" \
    -o "${OUTPUT_DIR}_quiet" \
    -t "md,txt" \
    --structured \
    --quiet

echo "✅ 静默模式处理完成！"

# 示例7: 断点续传
echo ""
echo "🔄 示例7: 断点续传示例"
echo "继续之前中断的处理任务..."

../pdf2others-client \
    --api-key "$API_KEY" \
    --api-url "$API_URL" \
    -d "$SOURCE_DIR1" \
    -o "$OUTPUT_DIR" \
    --resume \
    --verbose

echo "✅ 断点续传完成！"

# 示例8: 按文件顺序限制处理数量
echo ""
echo "🔄 示例8: 仅处理最新的PDF"
echo "按文件名从新到旧处理前50个PDF文件..."

../pdf2others-client \
    --api-key "$API_KEY" \
    --api-url "$API_URL" \
    -d "$SOURCE_DIR1" \
    -o "${OUTPUT_DIR}_latest" \
    --order new2old \
    --max-files 50 \
    --structured

echo "✅ 最新PDF处理完成！"

# 实用工具示例

echo ""
echo "🛠️  实用工具示例"
echo "===================="

# 查看处理状态
echo ""
echo "📊 查看当前处理状态："
../pdf2others-client show-status

# 清理状态文件
echo ""
echo "🧹 清理状态文件："
echo "注意：这将删除断点续传信息！"
# ../pdf2others-client clean-state  # 取消注释以执行

echo ""
echo "🎉 所有高级示例完成！"
echo ""
echo "💡 高级技巧："
echo "   1. 使用 --concurrency 调整并发数以优化性能"
echo "   2. 使用 --resume 在网络中断后继续处理"
echo "   3. 使用 --dry-run 预览处理结果"
echo "   4. 使用 --verbose 获取详细的处理信息"
echo "   5. 使用 --force 重新处理已完成的文件"
echo "   6. 使用多个 -d 参数处理多个目录"
echo "   7. 使用 --flat 或 --structured 选择输出模式"
echo "   8. 使用 --order 与 --max-files 控制处理顺序和数量"
echo ""
echo "📚 更多信息请查看 README.md"
