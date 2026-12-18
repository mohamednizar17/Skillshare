import uuid
from rest_framework.views import exception_handler


def api_exception_handler(exc, context):
    response = exception_handler(exc, context)
    if response is None:
        return None
    data = response.data
    if isinstance(data, dict) and "detail" in data:
        message = str(data["detail"])
        field_errors = {}
    elif isinstance(data, dict):
        message = "Please correct the highlighted fields."
        field_errors = data
    else:
        message = str(data)
        field_errors = {}
    code = getattr(exc, "default_code", "error")
    response.data = {
        "error": {
            "code": str(code).upper(),
            "message": message,
            "field_errors": field_errors,
            "request_id": context.get("request").headers.get("X-Request-ID", f"req_{uuid.uuid4().hex[:12]}"),
        }
    }
    return response
