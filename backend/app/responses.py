"""统一响应结构：{code, message, data}。"""


def ok(data=None, message: str = "ok") -> dict:
    return {"code": 0, "message": message, "data": data}
