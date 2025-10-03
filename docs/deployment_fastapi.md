# pdf2othersAPI FastAPI 部署指南

本文档说明如何在 **仅依赖 FastAPI** 的前提下运行 pdf2othersAPI，并在没有
外部 Web 服务器（如 Nginx）的情况下保障高并发与可靠性。

---

## 1. 运行环境准备

- **Python 版本**：3.10 及以上，推荐使用仓库附带的 `venv`。
- **依赖安装**：`pip install -r requirements.txt`。
- **可选性能增强**：`pip install gunicorn uvicorn[standard]`（会安装 `uvloop`、`httptools`），
  能显著提升 asyncio 调度与 HTTP 解析性能。
- **操作系统调优**：
  - 调整文件描述符上限：`ulimit -n 65536`。
  - 使用高速磁盘（SSD/NVMe）存放缓存目录 `storage.pdfs_path`。
  - 确保磁盘带宽足够支撑大文件下载与后台转换产生的读写操作。

---

## 2. 应用配置要点

所有配置集中在 `app/config.py`，可通过环境变量覆盖。与性能相关的常见选项：

| 配置项                                  | 作用说明                                                                      |
|-----------------------------------------|-------------------------------------------------------------------------------|
| `storage.pdfs_path`                     | 缓存 pdf/md/txt/images 的根目录。建议挂载至高性能存储。                           |
| `performance.max_concurrent_conversions`| 后台 PDF 转换并发上限，避免 CPU 遭遇过载。                                      |
| `async_task.queue_size`                 | 后台任务队列大小，队列满时新任务会进入数据库备用。                                |
| `cleanup.*`                             | 控制缓存/临时文件清理频率，可根据业务需求调整保留周期。                           |

通过 `.env` 或部署平台的环境变量，可轻松在不同环境下定制这些参数。

---

## 3. FastAPI 静态文件优化

`app/api/static.py` 已针对高并发进行优化：

- 均使用 `FileResponse`，内部利用 `sendfile` 直接交给内核处理，支持 Range 请求。
- 返回头包含 `Cache-Control: public, max-age=31536000, immutable` 与 `ETag`，
  浏览器能长时间复用缓存，减少重复下载。
- 自动兼容旧版路径结构，方便平滑升级。

### 使用建议

- 通过多个 FastAPI worker（见下文 Gunicorn 配置）消除 CPU 密集型转换任务与静态
  下载之间的抢占问题。
- 如需对 Markdown/TXT 启用压缩，请在前端负载均衡或 CDN 层启用 gzip/brotli。
- 若部署在容器环境，确保容器对缓存目录拥有读写权限。

---

## 4. 进程管理：Gunicorn + Uvicorn

推荐使用 Gunicorn 管理多个 Uvicorn worker 进程，以发挥多核优势并提升连接吞吐：

```bash
# 激活虚拟环境
source venv/bin/activate

export LOG_LEVEL=info
export API_HOST=0.0.0.0
export API_PORT=8000

# 启动 Gunicorn
exec gunicorn \
  "main:app" \
  --bind "${API_HOST:-0.0.0.0}:${API_PORT:-8000}" \
  --workers "10" \
  --worker-class "uvicorn.workers.UvicornWorker" \
  --worker-connections 1000 \
  --timeout 120 \
  --graceful-timeout 30 \
  --log-level "${LOG_LEVEL:-info}" \
  --access-logfile '-' \
  --error-logfile '-'
```

**参数说明**

- `workers`：一般取 CPU 核心数的 2 倍或通过压测结果调整。
- `worker-connections`：每个 worker 可同时处理的连接数，增大可提升 keep-alive
  性能。
- `timeout`：静态文件响应较快，120 秒足够；若转换耗时很长可适度调大。
- `--preload`：在配置稳定后可开启，减少内存占用并加快 worker 启动。

### systemd 示例

```
[Unit]
Description=pdf2othersAPI service
After=network.target

[Service]
WorkingDirectory=/opt/pdf2othersAPI
EnvironmentFile=/opt/pdf2othersAPI/.env
ExecStart=/opt/pdf2othersAPI/venv/bin/gunicorn \
  "main:app" \
  --bind 0.0.0.0:8080 \
  --workers 8 \
  --worker-class uvicorn.workers.UvicornWorker \
  --worker-connections 1000 \
  --timeout 120
Restart=always
User=pdf2others
Group=pdf2others

[Install]
WantedBy=multi-user.target
```

启用方式：`sudo systemctl enable --now pdf2others`。

---

## 5. 后台处理进程

`main.py` 的 `lifespan` 钩子中启动了 PDF 转换进程池。部署时需关注：

- CPU & 内存资源：转换任务通常 CPU 密集，可通过配置 `settings.vllm_parallel_size`
  调整并发数。
- 均衡后台进程数量与前端 worker 数，以免竞争资源导致瓶颈。
- 可在 `/health` 路由或日志中监控进程池状态，必要时扩展健康检查。

---

## 6. 可观测性

- **日志**：使用 `structlog` 输出结构化日志，可汇总至 ELK、Loki 等系统。
- **指标**：可选用 `prometheus_fastapi_instrumentator` 等库接入 Prometheus。
- **追踪**：如需分布式链路追踪，可结合 OpenTelemetry。

---

## 7. 部署流程建议

1. 构建最新版本，执行 `./venv/bin/python -m pytest` 确保通过（注意需要可用的
   数据库连接以运行认证全流程测试）。
2. 在预发布环境验证，确认转换、静态下载与缓存行为正常。
3. 生产发布采用蓝绿或灰度策略；Gunicorn 支持优雅重载：`kill -HUP <master pid>`
   即可平滑更新 worker。
4. 发布期间关注日志、错误率与响应时间，确保服务稳定。

---

## 8. 安全检查表

- 为 API Key 设置合理的生命周期，定期轮换；确保 `auth_enabled=True`。
- 必须通过 HTTPS 提供服务；可在负载均衡层终止 TLS，再将请求转发到 FastAPI。
- 限制缓存目录访问权限，仅允许服务账号读写。
- 定期备份数据库与缓存关键数据，保障意外恢复能力。

---

通过以上配置与调优，在无外部 Web 服务器的情况下，亦能让 pdf2othersAPI 以
FastAPI 为核心承载大量并发请求、快速返回静态缓存结果，并保持安全、易运维。
