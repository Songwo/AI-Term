from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.text import Text
from rich import box
from pyfiglet import Figlet
from typing import List, Optional
from ai_nexus.config import AIProfile


class UIRenderer:
    """UI渲染器"""

    # Dracula配色方案
    COLORS = {
        'background': '#282a36',
        'current_line': '#44475a',
        'foreground': '#f8f8f2',
        'comment': '#6272a4',
        'cyan': '#8be9fd',
        'green': '#50fa7b',
        'orange': '#ffb86c',
        'pink': '#ff79c6',
        'purple': '#bd93f9',
        'red': '#ff5555',
        'yellow': '#f1fa8c',
    }

    def __init__(self):
        self.console = Console()

    def print_banner(self):
        """打印启动横幅"""
        f = Figlet(font='slant')
        banner_text = f.renderText('AI-NEXUS')

        # 创建渐变色文本
        lines = banner_text.split('\n')
        for i, line in enumerate(lines):
            # 从青色到紫色的渐变
            if i % 2 == 0:
                self.console.print(line, style="bold cyan")
            else:
                self.console.print(line, style="bold magenta")

        self.console.print(
            "AI 环境管理工具",
            style="bold yellow",
            justify="center"
        )
        self.console.print()

    def render_profiles_table(self, profiles: List[AIProfile], status_map: dict = None):
        """渲染配置列表表格"""
        table = Table(
            title="AI 配置列表",
            box=box.ROUNDED,
            show_header=True,
            header_style="bold magenta",
            border_style="cyan"
        )

        table.add_column("状态", style="cyan", width=4)
        table.add_column("名称", style="bold green", width=20)
        table.add_column("服务", style="yellow", width=12)
        table.add_column("模型", style="purple", width=20)
        table.add_column("最后使用", style="dim", width=20)

        for profile in profiles:
            # 获取状态指示器
            status = "N/A"
            if status_map and profile.name in status_map:
                status = status_map[profile.name]

            last_used = profile.last_used.strftime("%Y-%m-%d %H:%M") if profile.last_used else "从未使用"

            table.add_row(
                status,
                profile.name,
                profile.service,
                profile.model or "默认",
                last_used
            )

        self.console.print(table)

    def render_profile_detail(self, profile: AIProfile):
        """渲染配置详情"""
        content = f"""
[bold cyan]名称:[/bold cyan] {profile.name}
[bold cyan]服务:[/bold cyan] {profile.service}
[bold cyan]API Base:[/bold cyan] {profile.api_base or '默认'}
[bold cyan]模型:[/bold cyan] {profile.model or '默认'}
[bold cyan]创建时间:[/bold cyan] {profile.created_at.strftime("%Y-%m-%d %H:%M:%S")}
[bold cyan]最后使用:[/bold cyan] {profile.last_used.strftime("%Y-%m-%d %H:%M:%S") if profile.last_used else '从未使用'}
"""

        if profile.env_vars:
            content += "\n[bold cyan]环境变量:[/bold cyan]\n"
            for key, value in profile.env_vars.items():
                content += f"  • {key}={value}\n"

        panel = Panel(
            content.strip(),
            title="配置详情",
            border_style="green",
            box=box.DOUBLE
        )

        self.console.print(panel)

    def print_success(self, message: str):
        """打印成功消息"""
        self.console.print(f"[OK] [bold green]{message}[/bold green]")

    def print_error(self, message: str):
        """打印错误消息"""
        self.console.print(f"[X] [bold red]{message}[/bold red]")

    def print_warning(self, message: str):
        """打印警告消息"""
        self.console.print(f"[WARN] [bold yellow]{message}[/bold yellow]")

    def print_info(self, message: str):
        """打印信息消息"""
        self.console.print(f"[INFO] [cyan]{message}[/cyan]")

    def render_history_table(self, entries: list):
        """渲染历史记录表格"""
        table = Table(
            title="使用历史",
            box=box.ROUNDED,
            show_header=True,
            header_style="bold magenta",
            border_style="cyan"
        )

        table.add_column("时间", style="dim", width=20)
        table.add_column("配置", style="green", width=20)
        table.add_column("命令", style="yellow", width=40)
        table.add_column("状态", style="cyan", width=8)

        for entry in entries:
            status = "[OK]" if entry.success else "[X]"
            table.add_row(
                entry.timestamp.strftime("%Y-%m-%d %H:%M:%S"),
                entry.profile,
                entry.command,
                status
            )

        self.console.print(table)

    def render_connectivity_result(self, service_name: str, is_available: bool, latency: Optional[float], error: Optional[str]):
        """渲染连通性测试结果"""
        if is_available:
            status = "ONLINE"
            latency_text = f"{latency:.0f}ms" if latency else "N/A"
            style = "bold green"
            content = f"""
[bold cyan]服务:[/bold cyan] {service_name}
[bold cyan]状态:[/bold cyan] [green]{status}[/green]
[bold cyan]延迟:[/bold cyan] {latency_text}
"""
        else:
            status = "OFFLINE"
            style = "bold red"
            content = f"""
[bold cyan]服务:[/bold cyan] {service_name}
[bold cyan]状态:[/bold cyan] [red]{status}[/red]
[bold cyan]错误:[/bold cyan] {error or '未知错误'}
"""

        panel = Panel(
            content.strip(),
            title="连通性测试",
            border_style=style,
            box=box.ROUNDED
        )

        self.console.print(panel)
