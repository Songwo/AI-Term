import asyncio
from typing import Optional, Tuple
import httpx
from rich.console import Console
from rich.spinner import Spinner
from rich.live import Live


class ConnectivityChecker:
    """API连通性检测器"""

    def __init__(self):
        self.console = Console()

    async def check_api(
        self,
        api_base: str,
        api_key: str,
        service: Optional[str] = None,
        timeout: float = 5.0
    ) -> Tuple[bool, Optional[float], Optional[str]]:
        """
        检查API连通性

        返回: (是否可用, 延迟(ms), 错误信息)
        """
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                import time
                start = time.time()

                normalized_base = api_base.rstrip("/")
                service_name = (service or "").lower()

                # 根据服务类型使用健康检查端点
                if service_name == "claude" or "anthropic" in normalized_base or "claude" in normalized_base:
                    # Claude API
                    response = await client.get(
                        f"{normalized_base}/v1/models",
                        headers={"x-api-key": api_key, "anthropic-version": "2023-06-01"}
                    )
                elif service_name in ("openai", "deepseek") or "openai" in normalized_base:
                    # OpenAI API
                    response = await client.get(
                        f"{normalized_base}/models" if normalized_base.endswith("/v1") else f"{normalized_base}/v1/models",
                        headers={"Authorization": f"Bearer {api_key}"}
                    )
                elif service_name == "gemini" or "googleapis" in normalized_base or "generativelanguage" in normalized_base:
                    # Gemini API
                    response = await client.get(
                        f"{normalized_base}/models",
                        params={"key": api_key}
                    )
                else:
                    # 通用检查
                    response = await client.get(normalized_base)

                latency = (time.time() - start) * 1000  # 转换为毫秒

                if response.status_code < 400:
                    return True, latency, None
                else:
                    raw_error = response.text.strip()
                    if raw_error:
                        return False, latency, f"HTTP {response.status_code}: {raw_error}"
                    return False, latency, f"HTTP {response.status_code}"

        except httpx.TimeoutException:
            return False, None, "连接超时"
        except Exception as e:
            return False, None, str(e)

    def get_status_indicator(self, is_available: bool, latency: Optional[float]) -> str:
        """获取状态指示器"""
        if not is_available:
            return "[DOWN]"
        elif latency is None:
            return "N/A"
        elif latency < 1000:
            return "[FAST]"
        elif latency < 2000:
            return "[OK]"
        else:
            return "[SLOW]"

    async def check_with_spinner(
        self,
        api_base: str,
        api_key: str,
        service_name: str,
        service: Optional[str] = None
    ) -> Tuple[bool, Optional[float], Optional[str]]:
        """带动画的连通性检查"""
        with Live(
            Spinner("dots", text=f"[cyan]正在验证 {service_name} 节点...[/cyan]"),
            console=self.console,
            transient=True
        ):
            result = await self.check_api(api_base, api_key, service=service)

        return result
