"""统一业务异常与错误码。"""

from __future__ import annotations


class BizError(Exception):
    """业务异常：由全局异常处理器转换为 {code, message, data} 响应。"""

    def __init__(self, message: str, code: int = 400, http_status: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.http_status = http_status


class NotFoundError(BizError):
    def __init__(self, message: str = "资源不存在") -> None:
        super().__init__(message, code=404, http_status=404)


class UnauthorizedError(BizError):
    def __init__(self, message: str = "未登录或登录已过期") -> None:
        super().__init__(message, code=401, http_status=401)


class ForbiddenError(BizError):
    def __init__(self, message: str = "没有访问权限") -> None:
        super().__init__(message, code=403, http_status=403)


class ValidationError(BizError):
    def __init__(self, message: str = "参数校验失败") -> None:
        super().__init__(message, code=422, http_status=422)


class InferenceError(BizError):
    def __init__(self, message: str = "推理失败") -> None:
        super().__init__(message, code=500, http_status=500)