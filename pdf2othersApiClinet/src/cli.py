"""
命令行接口模块
"""

import click
from pathlib import Path
from typing import List, Optional
from config import ClientConfig, load_config_from_env
from exceptions import ConfigurationError


@click.command()
@click.option('--api-key', required=True, 
              help='API密钥（必需）')
@click.option('--api-url', default='http://localhost:8000', 
              help='API服务器地址（默认: http://localhost:8000）')
@click.option('-d', '--directory', 'directories', multiple=True, required=True, 
              help='源目录（可多次指定）')
@click.option('-r', '--recursive', is_flag=True, 
              help='递归扫描子目录')
@click.option('-o', '--output', required=True, 
              help='输出基础路径')
@click.option('-t', '--types', default='md,txt', 
              help='下载类型，逗号分隔：md|txt|jpg|pdf|all|alltrans（默认: md,txt）')
@click.option('-p', '--flat', 'flat_mode', is_flag=True, 
              help='平铺模式（所有文件保存在同一目录）')
@click.option('-c', '--structured', 'structured_mode', is_flag=True, 
              help='结构化模式（按源PDF目录结构保存）')
@click.option('--concurrency', default=3, type=int, 
              help='并发数（默认: 3，范围: 1-10）')
@click.option('--resume', is_flag=True, 
              help='断点续传模式')
@click.option('--force', is_flag=True, 
              help='强制重新处理所有文件')
@click.option('--dry-run', is_flag=True, 
              help='试运行模式（不实际下载文件）')
@click.option('--quiet', is_flag=True, 
              help='静默模式（只显示错误）')
@click.option('--verbose', is_flag=True, 
              help='详细模式（显示调试信息）')
@click.option('--timeout', default=300, type=int,
              help='请求超时时间（秒，默认: 300）')
@click.option('--max-retries', default=3, type=int,
              help='最大重试次数（默认: 3）')
@click.option('--order', type=click.Choice(['old2new', 'new2old']), default='old2new',
              show_default=True, help='PDF文件处理顺序（old2new: 从旧到新，new2old: 从新到旧）')
@click.option('--max-files', type=int, default=None,
              help='最多处理的PDF文件数量（默认: 处理全部）')
@click.version_option(version='1.0.0', prog_name='pdf2others-client')
def cli(api_key: str, api_url: str, directories: tuple, recursive: bool,
        output: str, types: str, flat_mode: bool, structured_mode: bool,
        concurrency: int, resume: bool, force: bool, dry_run: bool,
        quiet: bool, verbose: bool, timeout: int, max_retries: int,
        order: str, max_files: Optional[int]):
    """
    PDF2others API 客户端
    
    批量转换PDF文件为Markdown、文本和图片格式。
    
    示例:
    
    \b
    # 基础使用
    pdf2others-client --api-key "your_key" -d "/path/to/pdfs" -o "/path/to/output"
    
    \b
    # 递归扫描多目录，下载所有格式
    pdf2others-client --api-key "your_key" -d "/dir1" -d "/dir2" --recursive \\
        -o "/output" -t "all" --structured --concurrency 5
    
    \b
    # 断点续传
    pdf2others-client --api-key "your_key" -d "/pdfs" -o "/output" --resume
    """
    # 解析文件类型
    type_list = [t.strip().lower() for t in types.split(',')]
    
    # 创建配置对象
    config = ClientConfig(
        api_url=api_url,
        api_key=api_key,
        output_path=output,
        directories=list(directories),
        recursive=recursive,
        types=type_list,
        flat_mode=flat_mode,
        structured_mode=structured_mode,
        concurrency=concurrency,
        resume=resume,
        force=force,
        dry_run=dry_run,
        quiet=quiet,
        verbose=verbose,
        timeout=timeout,
        max_retries=max_retries,
        order=order,
        max_files=max_files
    )
    
    try:
        # 从环境变量加载额外配置
        config = load_config_from_env(config)
        
        # 验证配置
        config.validate()
        
        return config
        
    except ConfigurationError as e:
        click.echo(f"❌ 配置错误: {e}", err=True)
        raise click.Abort()
    except Exception as e:
        click.echo(f"❌ 未知错误: {e}", err=True)
        raise click.Abort()


def parse_args() -> ClientConfig:
    """
    解析命令行参数

    Returns:
        客户端配置对象

    Raises:
        click.Abort: 当参数解析失败时
    """
    try:
        result = cli(standalone_mode=False)
    except click.exceptions.Exit as e:
        # Click 在处理 --help 或 --version 时会通过 Exit 退出
        raise SystemExit(e.exit_code)
    except click.ClickException as e:
        e.show()
        raise click.Abort()
    
    # 当 Click 在非 standalone 模式下处理帮助时会返回退出码（int）
    if isinstance(result, int):
        raise SystemExit(result)

    if result is None:
        raise SystemExit(0)

    return result


@click.group()
def main_group():
    """PDF2others API 客户端工具集"""
    pass


@main_group.command()
@click.option('--api-key', required=True, help='API密钥')
@click.option('--api-url', default='http://localhost:8000', help='API服务器地址')
def test_connection(api_key: str, api_url: str):
    """测试API连接"""
    from api_client import validate_api_connection
    from config import ClientConfig
    
    config = ClientConfig(api_key=api_key, api_url=api_url)
    
    click.echo("🔍 测试API连接...")
    
    if validate_api_connection(config):
        click.echo("✅ API连接成功")
    else:
        click.echo("❌ API连接失败")
        raise click.Abort()


@main_group.command()
@click.option('--state-file', default='.pdf2others_state.json', 
              help='状态文件路径')
def show_status(state_file: str):
    """显示当前处理状态"""
    from storage import StateStorage, TaskState
    
    storage = StateStorage(state_file)
    task_state = TaskState(storage)
    
    if not task_state.load_state():
        click.echo("📭 没有找到状态文件")
        return
    
    stats = task_state.get_statistics()
    
    click.echo("📊 当前处理状态:")
    click.echo(f"  总文件数: {stats.get('total_files', 0)}")
    click.echo(f"  已完成: {stats.get('completed', 0)}")
    click.echo(f"  处理失败: {stats.get('failed', 0)}")
    click.echo(f"  待处理: {stats.get('pending', 0)}")
    click.echo(f"  处理中: {stats.get('processing', 0)}")


@main_group.command()
@click.option('--state-file', default='.pdf2others_state.json',
              help='状态文件路径')
@click.confirmation_option(prompt='确定要清理状态文件吗？')
def clean_state(state_file: str):
    """清理状态文件"""
    from storage import StateStorage
    
    storage = StateStorage(state_file)
    storage.delete_state()
    
    click.echo("🧹 状态文件已清理")


@main_group.command()
@click.argument('directories', nargs=-1, required=True)
@click.option('-r', '--recursive', is_flag=True, help='递归扫描')
@click.option('--order', type=click.Choice(['old2new', 'new2old']), default='old2new',
              show_default=True, help='PDF文件排序方式')
@click.option('--max-files', type=int, default=None,
              help='最多显示的PDF文件数量（默认显示全部）')
def scan(directories: tuple, recursive: bool, order: str, max_files: Optional[int]):
    """扫描目录中的PDF文件（不执行转换）"""
    from scanner import scan_pdf_files
    from scanner import format_file_size
    
    try:
        if max_files is not None and max_files <= 0:
            raise click.BadParameter('max-files 必须为正整数', param_name='max_files')

        pdf_files = scan_pdf_files(
            list(directories), recursive, order=order, max_files=max_files
        )
        
        if not pdf_files:
            click.echo("📭 没有找到PDF文件")
            return
        
        click.echo(f"📄 发现 {len(pdf_files)} 个PDF文件:")
        
        total_size = 0
        for i, pdf_file in enumerate(pdf_files[:20], 1):  # 最多显示20个
            file_size = pdf_file.stat().st_size
            total_size += file_size
            size_str = format_file_size(file_size)
            click.echo(f"  {i:3d}. {pdf_file} ({size_str})")
        
        if len(pdf_files) > 20:
            remaining = len(pdf_files) - 20
            click.echo(f"  ... 还有 {remaining} 个文件")
        
        click.echo(f"\n📊 统计信息:")
        click.echo(f"  总文件数: {len(pdf_files)}")
        click.echo(f"  总大小: {format_file_size(total_size)}")
        
        if pdf_files:
            avg_size = total_size // len(pdf_files)
            click.echo(f"  平均大小: {format_file_size(avg_size)}")
    
    except Exception as e:
        click.echo(f"❌ 扫描失败: {e}", err=True)
        raise click.Abort()


def validate_cli_args(config: ClientConfig) -> None:
    """
    验证命令行参数的逻辑一致性
    
    Args:
        config: 客户端配置
        
    Raises:
        ConfigurationError: 当参数不一致时
    """
    # 检查冲突的选项
    if config.quiet and config.verbose:
        raise ConfigurationError("不能同时使用 --quiet 和 --verbose 选项")
    
    if config.force and config.resume:
        # 警告用户，但允许继续（force会覆盖resume）
        click.echo("⚠️  警告: --force 选项会忽略 --resume，将重新处理所有文件", err=True)
    
    if config.dry_run and config.resume:
        raise ConfigurationError("试运行模式不支持断点续传")
    
    # 检查目录权限
    for directory in config.directories:
        dir_path = Path(directory)
        if not dir_path.exists():
            raise ConfigurationError(f"目录不存在: {directory}")
        
        if not dir_path.is_dir():
            raise ConfigurationError(f"路径不是目录: {directory}")
    
    # 检查输出路径
    output_path = Path(config.output_path)
    if output_path.exists() and not output_path.is_dir():
        raise ConfigurationError(f"输出路径已存在且不是目录: {config.output_path}")


def display_config_summary(config: ClientConfig) -> None:
    """显示配置摘要"""
    click.echo("📋 配置摘要:")
    click.echo(f"  API地址: {config.api_url}")
    click.echo(f"  API密钥: {'***' + config.api_key[-8:] if len(config.api_key) > 8 else '***'}")
    click.echo(f"  源目录: {', '.join(config.directories)}")
    click.echo(f"  递归扫描: {'是' if config.recursive else '否'}")
    click.echo(f"  输出路径: {config.output_path}")
    click.echo(f"  输出模式: {'平铺' if config.flat_mode else '结构化'}")
    click.echo(f"  文件类型: {', '.join(config.types)}")
    click.echo(f"  并发数: {config.concurrency}")
    click.echo(f"  排序方式: {'从旧到新' if config.order == 'old2new' else '从新到旧'}")
    click.echo(f"  最大处理文件数: {config.max_files if config.max_files is not None else '全部'}")
    click.echo(f"  断点续传: {'启用' if config.resume else '禁用'}")
    click.echo(f"  强制重新处理: {'是' if config.force else '否'}")
    click.echo(f"  试运行模式: {'是' if config.dry_run else '否'}")
    click.echo()


if __name__ == "__main__":
    # 允许作为模块运行
    main_group()
